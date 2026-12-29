"""CORE/plugins.py — Plugin come pacchetto di tool + skill + system prompt.

Un plugin è un manifest dichiarativo (``PLUGINS/<id>/plugin.toml`` o
``.json``) che compone capacità già esistenti:

- tool: nomi presenti in ``CORE.tools.TOOL_SIGNATURES``;
- skill: ``SKILLS/*.md`` (Worker) e ``.opencode/skill/*/SKILL.md``;
- system prompt specifico dello scopo;
- permessi (read/write/bash/git/network/test) e allow-list dei tool.

La discovery riusa gli stessi indici di tool e skill, con ranking lessicale
(TF semplice, zero LLM/rete). Il modulo non importa né esegue codice del
plugin: il manifest è solo dati.
"""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path
from typing import Optional

try:  # Python 3.11+
    import tomllib
except ImportError:  # pragma: no cover - fallback per ambienti vecchi
    try:
        import tomli as tomllib  # type: ignore[no-redef]
    except ImportError:  # pragma: no cover
        tomllib = None  # type: ignore[assignment]


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PLUGINS_DIR = BASE_DIR / "PLUGINS"
DEFAULT_STATE_FILE = BASE_DIR / "state" / "plugins.json"

VALID_PERMISSIONS = frozenset({
    "read", "write", "bash", "git", "network", "test",
})

REQUIRED_FIELDS = (
    "id", "name", "description", "version",
    "tools", "skills", "system_prompt", "permissions",
)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

# Scope richiesto da ogni tool noto. I tool non elencati (ma registrati)
# ricadono su "read": il manifest deve comunque dichiararlo.
TOOL_SCOPES: dict[str, str] = {
    "read_file": "read",
    "read_document": "read",
    "read_file_slice": "read",
    "list_refs": "read",
    "api_lookup": "read",
    "list_files": "read",
    "analyze_project": "read",
    "find_references": "read",
    "search": "read",
    "retrieve_similar_task": "read",
    "list_subagents": "read",
    "get_subagent_report": "read",
    "analyze_complexity": "read",
    "get_call_graph": "read",
    "find_dead_code": "read",
    "list_tools": "read",
    "show_symbol": "read",
    "verify_file_contains": "read",

    "write_file": "write",
    "patch_code": "write",
    "edit_file": "write",
    "edit_multi": "write",
    "edit_range": "write",
    "add_docstring": "write",
    "delete_file": "write",
    "move_file": "write",
    "rename_symbol": "write",
    "restore_snapshot": "write",
    "extract_method": "write",
    "spawn_subagent": "write",

    "run_bash": "bash",
    "run_macro": "bash",

    "lint_code": "test",
    "run_test_suite": "test",

    "git_commit": "git",
    "git_diff": "git",
    "git_status": "git",
    "git_log": "git",
    "git_branch": "git",
    "git_merge": "git",
    "git_pull": "git",
    "git_push": "git",
    "git_remote": "git",
}


class PluginError(Exception):
    """Errore esplicito di manifest, loader o permessi del plugin."""


def _default_tools() -> dict[str, str]:
    try:
        from CORE.tools import TOOL_SIGNATURES
        return dict(TOOL_SIGNATURES)
    except Exception:
        return {}


def _default_skills() -> list[dict]:
    """Unisce le skill del Worker e quelle del layer agente, senza duplicati."""
    out: dict[str, dict] = {}

    try:
        from CORE.skills import list_skills as worker_skills
        for sk in worker_skills():
            sid = str(sk.get("id") or "").strip()
            if not sid:
                continue
            out.setdefault(sid, {
                "id": sid,
                "name": sid,
                "title": str(sk.get("title") or sid),
                "description": "",
                "keywords": list(sk.get("keywords") or []),
                "body": str(sk.get("body") or ""),
                "source": "worker",
                "path": str(BASE_DIR / "SKILLS" / str(sk.get("file") or "")),
            })
    except Exception:
        pass

    try:
        from CORE.chat_context import list_skills as chat_skills, skill_body
        for sk in chat_skills():
            sid = str(sk.get("name") or "").strip()
            if not sid:
                continue
            try:
                body = skill_body(sid)
            except Exception:
                body = ""
            out.setdefault(sid, {
                "id": sid,
                "name": sid,
                "title": sid,
                "description": str(sk.get("description") or ""),
                "keywords": [],
                "body": body,
                "source": "opencode",
                "path": str(sk.get("path") or ""),
            })
    except Exception:
        pass

    return list(out.values())


def _skill_id(entry: dict) -> str:
    return str(entry.get("id") or entry.get("name") or "").strip()



def _skill_block(title: str, body: str) -> str:
    return (
        f"## SKILL — follow this recipe EXACTLY\n({title})\n\n"
        f"{body}\n\n(End of SKILL: when in doubt, follow the "
        f"recipe instead of inventing.)"
    )
def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value).strip()
    return [text] if text else []


def _dedup(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out



def _validate_permissions(data: dict, errors: list[str]) -> set[str]:
    raw_perms = data.get("permissions")
    permissions: set[str] = set()
    if "permissions" in data:
        if not isinstance(raw_perms, list):
            errors.append("permissions deve essere una lista")
        else:
            permissions = set(_as_list(raw_perms))
            invalid = sorted(permissions - VALID_PERMISSIONS)
            for perm in invalid:
                errors.append(f"permesso sconosciuto: {perm}")
    return permissions
def _validate_tool_permissions(raw_tools, tools, permissions, errors):
    # Ogni tool dichiarato deve avere il permesso del suo scope.
    if not isinstance(raw_tools, list):
        return
    for tool in _as_list(raw_tools):
        if tool not in tools:
            continue
        scope = TOOL_SCOPES.get(tool, "read")
        if scope not in permissions:
            errors.append(
                f"tool '{tool}' richiede permesso '{scope}' non dichiarato")


def validate_manifest(data, known_tools=None,
                      known_skills=None) -> list[str]:
    """Ritorna la lista degli errori del manifest (vuota = valido)."""
    if not isinstance(data, dict):
        return ["manifest non è un dizionario"]

    tools = _default_tools() if known_tools is None else dict(known_tools)
    skills = _default_skills() if known_skills is None else list(known_skills)
    skill_ids = {_skill_id(s) for s in skills if _skill_id(s)}

    errors: list[str] = []
    for field in REQUIRED_FIELDS:
        if field not in data:
            errors.append(f"campo obbligatorio mancante: {field}")

    pid = str(data.get("id") or "").strip()
    if pid and not _ID_RE.match(pid):
        errors.append(
            f"id non valido: '{pid}' (usa minuscole, cifre, _ o -)")

    for field in ("name", "description", "version", "system_prompt"):
        value = data.get(field)
        if field in data and (not isinstance(value, str) or not value.strip()):
            errors.append(f"{field} deve essere una stringa non vuota")

    raw_tools = data.get("tools")
    if "tools" in data:
        if not isinstance(raw_tools, list):
            errors.append("tools deve essere una lista")
        else:
            for tool in _as_list(raw_tools):
                if tool not in tools:
                    errors.append(f"tool sconosciuto: {tool}")

    raw_skills = data.get("skills")
    if "skills" in data:
        if not isinstance(raw_skills, list):
            errors.append("skills deve essere una lista")
        else:
            for skill in _as_list(raw_skills):
                if skill not in skill_ids:
                    errors.append(f"skill sconosciuta: {skill}")

    permissions = _validate_permissions(data, errors)

    if "enabled" in data and not isinstance(data.get("enabled"), bool):
        errors.append("enabled deve essere booleano")
    if "keywords" in data and not isinstance(data.get("keywords"), list):
        errors.append("keywords deve essere una lista")
    if "tests" in data and not isinstance(data.get("tests"), list):
        errors.append("tests deve essere una lista")

    _validate_tool_permissions(raw_tools, tools, permissions, errors)
    return errors



def _read_manifest_data(path: Path):
    if path.suffix.lower() == ".toml":
        if tomllib is None:
            raise PluginError("tomllib non disponibile: serve Python 3.11+")
        try:
            return tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise PluginError(f"TOML non valido in {path}: {exc}") from exc
    if path.suffix.lower() == ".json":
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise PluginError(f"JSON non valido in {path}: {exc}") from exc
    raise PluginError(f"estensione manifest non supportata: {path.suffix}")
def load_plugin(path, known_tools=None, known_skills=None) -> dict:
    """Legge e valida un manifest ``plugin.toml`` o ``plugin.json``."""
    path = Path(path)
    if not path.is_file():
        raise PluginError(f"manifest non trovato: {path}")

    data = _read_manifest_data(path)

    errors = validate_manifest(
        data, known_tools=known_tools, known_skills=known_skills)
    if errors:
        raise PluginError(
            f"manifest non valido ({path}): " + "; ".join(errors))

    pid = str(data.get("id") or "").strip()
    if path.parent.name != pid:
        raise PluginError(
            f"id '{pid}' diverso dalla cartella '{path.parent.name}'")

    return {
        "id": pid,
        "name": str(data.get("name") or "").strip(),
        "description": str(data.get("description") or "").strip(),
        "version": str(data.get("version") or "").strip(),
        "keywords": _dedup(_as_list(data.get("keywords"))),
        "tools": _dedup(_as_list(data.get("tools"))),
        "skills": _dedup(_as_list(data.get("skills"))),
        "system_prompt": str(data.get("system_prompt") or "").strip(),
        "permissions": _dedup(_as_list(data.get("permissions"))),
        "tests": _dedup(_as_list(data.get("tests"))),
        "enabled": bool(data.get("enabled", True)),
        "path": str(path),
    }


def _tokenize(text: str) -> list[str]:
    try:
        from CORE.retrieval import tokenize
        return tokenize(text)
    except Exception:
        return re.findall(r"[a-z0-9_]+", (text or "").lower())


def _score(query_tokens: list[str], text: str) -> float:
    tokens = set(_tokenize(text))
    return float(sum(1 for token in query_tokens if token in tokens))


class PluginRegistry:
    """Carica i manifest, applica lo stato enabled e compone i prompt."""

    def __init__(self, root=None, state_file=None, tools=None, skills=None):
        self.root = (Path(root) if root is not None
                     else DEFAULT_PLUGINS_DIR)
        self.state_file = (Path(state_file) if state_file is not None
                           else DEFAULT_STATE_FILE)
        self.tools = dict(_default_tools() if tools is None else tools)
        self.skills = list(_default_skills() if skills is None else skills)

        self._plugins: dict[str, dict] = {}
        self._cache: dict[str, tuple[int, int, dict]] = {}
        self._state: dict[str, bool] = {}

    # ── caricamento ───────────────────────────────────────────────
    def _plugin_paths(self) -> list[Path]:
        if not self.root.is_dir():
            return []
        paths = list(self.root.glob("*/plugin.toml"))
        paths += list(self.root.glob("*/plugin.json"))
        return sorted(paths, key=lambda p: str(p))

    def load(self, force: bool = False) -> dict[str, dict]:
        plugins: dict[str, dict] = {}
        for path in self._plugin_paths():
            try:
                stat = path.stat()
            except OSError as exc:
                raise PluginError(f"manifest non leggibile: {path}: {exc}") from exc

            key = str(path)
            cached = self._cache.get(key)
            if (not force and cached is not None
                    and cached[0] == stat.st_mtime_ns
                    and cached[1] == stat.st_size):
                plugin = copy.deepcopy(cached[2])
            else:
                plugin = load_plugin(
                    path, known_tools=self.tools,
                    known_skills=self.skills,
                )
                self._cache[key] = (
                    stat.st_mtime_ns, stat.st_size, copy.deepcopy(plugin))

            if plugin["id"] in plugins:
                raise PluginError(f"plugin duplicato: {plugin['id']}")
            plugins[plugin["id"]] = plugin

        self._plugins = plugins
        self._state = self._read_state()
        for pid, enabled in self._state.items():
            if pid in self._plugins:
                self._plugins[pid]["enabled"] = bool(enabled)
        return dict(self._plugins)

    def get(self, plugin_id: str) -> Optional[dict]:
        return self._plugins.get(str(plugin_id))

    def scan(self) -> dict:
        """Scansione tollerante per la GUI: plugin validi + errori.

        A differenza di ``load()``, un manifest rotto (tool/skill mancante,
        TOML invalido) non interrompe gli altri: viene riportato in
        ``errors`` così il pannello Plugin può mostrare la dipendenza
        mancante. I plugin validi popolano comunque ``self._plugins``.
        """
        plugins: dict[str, dict] = {}
        errors: list[dict] = []
        for path in self._plugin_paths():
            try:
                plugin = load_plugin(
                    path, known_tools=self.tools, known_skills=self.skills)
            except PluginError as exc:
                errors.append({"path": str(path), "error": str(exc)})
                continue
            if plugin["id"] in plugins:
                errors.append({
                    "path": str(path),
                    "error": f"plugin duplicato: {plugin['id']}",
                })
                continue
            plugins[plugin["id"]] = plugin

        state = self._read_state()
        for pid, enabled in state.items():
            if pid in plugins:
                plugins[pid]["enabled"] = bool(enabled)
        self._plugins = plugins
        return {"plugins": list(plugins.values()), "errors": errors}

    def enabled_plugins(self) -> list[dict]:
        return sorted(
            (p for p in self._plugins.values() if p.get("enabled", True)),
            key=lambda p: p["id"],
        )

    # ── stato enabled persistente ─────────────────────────────────
    def _read_state(self) -> dict[str, bool]:
        if not self.state_file.is_file():
            return {}
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            return {}
        raw = data.get("plugins", data) if isinstance(data, dict) else {}
        if not isinstance(raw, dict):
            return {}
        out: dict[str, bool] = {}
        for pid, value in raw.items():
            if isinstance(value, dict):
                out[str(pid)] = bool(value.get("enabled", True))
            else:
                out[str(pid)] = bool(value)
        return out

    def _write_state(self, state: dict[str, bool]) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "plugins": {
                pid: {"enabled": bool(enabled)}
                for pid, enabled in sorted(state.items())
            },
        }
        tmp = self.state_file.with_suffix(self.state_file.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.state_file)

    def set_enabled(self, plugin_id: str, enabled: bool) -> None:
        plugin_id = str(plugin_id)
        if plugin_id not in self._plugins:
            raise PluginError(f"plugin sconosciuto: {plugin_id}")
        self._plugins[plugin_id]["enabled"] = bool(enabled)
        state = self._read_state()
        state[plugin_id] = bool(enabled)
        self._write_state(state)




    def _discover_skills(self, query_tokens: list[str]) -> list[dict]:
        skills = []
        for skill in self.skills:
            sid = _skill_id(skill)
            if not sid:
                continue
            text = " ".join([
                sid,
                str(skill.get("title") or ""),
                str(skill.get("description") or ""),
                " ".join(skill.get("keywords") or []),
                str(skill.get("body") or ""),
            ])
            score = _score(query_tokens, text)
            if score > 0:
                skills.append({
                    "id": sid,
                    "name": sid,
                    "title": str(skill.get("title") or sid),
                    "source": str(skill.get("source") or ""),
                    "score": score,
                })
        skills.sort(key=lambda item: (-item["score"], item["id"]))
        return skills
    def _discover_tools(self, query_tokens: list[str]) -> list[dict]:
        tools = []
        for name, signature in self.tools.items():
            score = _score(query_tokens, f"{name} {signature}")
            if score > 0:
                tools.append({
                    "name": name,
                    "signature": signature,
                    "score": score,
                })
        tools.sort(key=lambda item: (-item["score"], item["name"]))
        return tools
    def _discover_plugins(self, query_tokens: list[str]) -> list[dict]:
        plugins = []
        for plugin in self._plugins.values():
            if not plugin.get("enabled", True):
                continue
            text = " ".join([
                plugin["id"], plugin["name"], plugin["description"],
                " ".join(plugin.get("keywords") or []),
                plugin["system_prompt"],
                " ".join(plugin.get("tools") or []),
            ])
            score = _score(query_tokens, text)
            if score > 0:
                plugins.append({
                    "id": plugin["id"],
                    "name": plugin["name"],
                    "score": score,
                })
        plugins.sort(key=lambda item: (-item["score"], item["id"]))
        return plugins
    # ── discovery unificata ───────────────────────────────────────
    def discover(self, query: str, k: int = 5) -> dict:
        empty = {"plugins": [], "tools": [], "skills": [], "refs": []}
        query = str(query or "").strip()
        if not query:
            return empty
        query_tokens = _tokenize(query)
        if not query_tokens:
            return empty
        limit = max(0, int(k))

        plugins = self._discover_plugins(query_tokens)

        tools = self._discover_tools(query_tokens)

        skills = self._discover_skills(query_tokens)

        return {
            "plugins": plugins[:limit],
            "tools": tools[:limit],
            "skills": skills[:limit],
            "refs": self._discover_refs(query_tokens, limit),
        }

    def _discover_refs(self, query_tokens: list[str], limit: int) -> list[dict]:
        refs_dir = BASE_DIR / "GUI" / "refs"
        if not refs_dir.is_dir() or limit <= 0:
            return []
        out = []
        for path in sorted(refs_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".md", ".txt"}:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")[:4000]
            except Exception:
                continue
            score = _score(query_tokens, f"{path.stem} {text}")
            if score > 0:
                out.append({
                    "name": path.stem,
                    "path": str(path),
                    "score": score,
                })
        out.sort(key=lambda item: (-item["score"], item["name"]))
        return out[:limit]

    # ── composizione prompt ───────────────────────────────────────
    def _skill_map(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for skill in self.skills:
            sid = _skill_id(skill)
            if sid:
                out[sid] = skill
        return out

    def _require_plugin(self, plugin_id: str) -> dict:
        plugin = self._plugins.get(str(plugin_id))
        if plugin is None:
            raise PluginError(f"plugin sconosciuto: {plugin_id}")
        if not plugin.get("enabled", True):
            raise PluginError(f"plugin disabilitato: {plugin_id}")
        return plugin



    def _collect_plugin_skills(self, plugin_id: str, plugin: dict, skill_map: dict[str, dict]) -> list[tuple[str, str]]:
        skills: list[tuple[str, str]] = []
        for sid in _dedup(plugin.get("skills") or []):
            skill = skill_map.get(sid)
            if skill is None:
                raise PluginError(
                    f"skill '{sid}' del plugin '{plugin_id}' non trovata")
            skills.append((
                str(skill.get("title") or sid),
                str(skill.get("body") or "").strip(),
            ))
        return skills
    def _plugin_tools_block(self, plugin_id: str, plugin: dict) -> str:
        tool_lines = []
        for name in _dedup(plugin.get("tools") or []):
            signature = self.tools.get(name)
            if not signature:
                raise PluginError(
                    f"tool '{name}' del plugin '{plugin_id}' non registrato")
            tool_lines.append(f"  - {name}: {signature}")
        return "TOOLS (solo quelli del plugin):\n" + "\n".join(tool_lines)

    def _budget_skill_blocks(self, skills: list[tuple[str, str]], max_chars: int, fixed: int) -> list[str]:
        if not (skills and max_chars and max_chars > 0):
            return [_skill_block(t, b) for t, b in skills]
        available = max_chars - fixed
        overhead = sum(len(_skill_block(title, "")) for title, _ in skills)
        body_budget = available - overhead
        total_body = sum(len(body) for _, body in skills)
        if total_body <= body_budget:
            return [_skill_block(t, b) for t, b in skills]
        remaining = max(0, body_budget)
        skill_blocks: list[str] = []
        for index, (title, body) in enumerate(skills):
            if index == len(skills) - 1:
                share = remaining
            else:
                share = min(
                    remaining,
                    int(body_budget * len(body) / total_body)
                    if total_body else 0,
                )
            remaining -= share
            if len(body) > share:
                marker = "\n...[truncated]"
                if share > len(marker):
                    body = body[:share - len(marker)].rstrip() + marker
                else:
                    body = body[:share]
            skill_blocks.append(_skill_block(title, body))
        return skill_blocks
    def compose_prompt(self, plugin_id: str, base_prompt: str = "",
                       task: str = "", max_chars: int = 4000) -> str:
        plugin = self._require_plugin(plugin_id)
        skill_map = self._skill_map()

        head_parts: list[str] = []
        if base_prompt:
            head_parts.append(str(base_prompt).strip())
        head_parts.append(
            f"## PLUGIN — {plugin['name']}\n{plugin['system_prompt']}")
        head = "\n\n".join(head_parts)

        tools_block = self._plugin_tools_block(plugin_id, plugin)
        task_block = f"TASK:\n{task}" if task else ""

        skills = self._collect_plugin_skills(plugin_id, plugin, skill_map)


        # Il budget taglia prima i corpi delle skill, mai la lista tool:
        # il modello deve sempre vedere cosa può chiamare.
        sep = "\n\n"
        blocks = 2 + len(skills) + (1 if task_block else 0)
        separators = len(sep) * (blocks - 1)
        fixed = len(head) + len(tools_block) + len(task_block) + separators
        skill_blocks = self._budget_skill_blocks(skills, max_chars, fixed)

        parts = [head, *skill_blocks, tools_block]
        if task_block:
            parts.append(task_block)

        prompt = "\n\n".join(parts)
        if max_chars and max_chars > 0 and len(prompt) > max_chars:
            # P7: preserva TOOLS/TASK; taglia skill blocks prima, poi head.
            core_parts = [head, tools_block] + ([task_block] if task_block else [])
            core = "\n\n".join(core_parts)
            if len(core) <= max_chars:
                # keep core, fit as much skill content as possible
                remaining = max_chars - len(core) - (len(sep) if skill_blocks else 0)
                kept = []
                for sb in skill_blocks:
                    if remaining <= 0:
                        break
                    if len(sb) <= remaining:
                        kept.append(sb); remaining -= len(sb) + len(sep)
                    else:
                        marker = "\n...[truncated]"
                        cut = max(0, remaining - len(marker))
                        kept.append(sb[:cut].rstrip() + marker)
                        remaining = 0
                parts = [head, *kept, tools_block] + ([task_block] if task_block else [])
                prompt = "\n\n".join(parts)
            if len(prompt) > max_chars:
                # last resort: keep TOOLS/TASK intact, trim head only
                tail = "\n\n".join([tools_block] + ([task_block] if task_block else []))
                marker = "\n...[truncated]"
                room = max_chars - len(tail) - len(sep) - len(marker)
                if room > 0:
                    prompt = head[:room].rstrip() + marker + sep + tail
                else:
                    # cannot satisfy budget without losing TOOLS/TASK; keep them.
                    prompt = tail[:max_chars]
        return prompt

    # ── permessi ──────────────────────────────────────────────────
    def check_tool(self, plugin_id: str, tool_name: str) -> None:
        plugin = self._require_plugin(plugin_id)
        tool_name = str(tool_name)
        if tool_name not in (plugin.get("tools") or []):
            raise PluginError(
                f"tool '{tool_name}' non dichiarato dal plugin '{plugin_id}'")
        if tool_name not in self.tools:
            raise PluginError(f"tool sconosciuto: {tool_name}")
        scope = TOOL_SCOPES.get(tool_name, "read")
        if scope not in (plugin.get("permissions") or []):
            raise PluginError(
                f"tool '{tool_name}' richiede permesso '{scope}' "
                f"non dichiarato dal plugin '{plugin_id}'")

    def allowed_tools(self, plugin_id: str) -> set[str]:
        plugin = self._require_plugin(plugin_id)
        permissions = set(plugin.get("permissions") or [])
        allowed = set()
        for name in plugin.get("tools") or []:
            if name not in self.tools:
                continue
            if TOOL_SCOPES.get(name, "read") in permissions:
                allowed.add(name)
        return allowed


__all__ = [
    "PluginError", "PluginRegistry", "TOOL_SCOPES", "VALID_PERMISSIONS",
    "load_plugin", "validate_manifest",
]
