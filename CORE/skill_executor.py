"""CORE/skill_executor.py — Generazione DIRETTA con skill (LLM SENZA tool).

Per modelli che non supportano il tool-calling: il loop ReAct del Worker
(write_file/lint_code come azioni del modello) e' sostituito da un ciclo
interamente lato HOST:

    prompt(skill + task) → risposta del modello → estrazione del blocco
    di codice → scrittura su disco → py_compile → VERIFICA RUNTIME
    (esecuzione reale: exit 0, niente traceback, marker NAME=value
    attesi presenti nel stdout) → se qualcosa fallisce:
    build_correction_prompt() → retry (fino a max_retries).

La verifica runtime (Fase 3) e' cio' che rende efficace il correction
loop sui fallimenti SEMANTICI: py_compile e' cieco sia sui crash a
runtime (NameError) sia sull'output sbagliato (SOMMA=55 invece di
5000050000) — l'esecuzione vede entrambi.

La skill qui vale DOPPIO: senza tool il modello non puo' "verificare",
quindi la ricetta (passi + template + DONE WHEN) e' l'unica bussola che
ha, e la verifica meccanica la fa il codice host (deterministica).

Usage CLI (test veloce, modello configurato in CONFIG/config.toml):
    python -m CORE.skill_executor "fammi un software di sommare 2 numeri" \
        --project project/PR_TEST_progetto --model worker_coder
"""

from __future__ import annotations

import logging
import py_compile
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from CORE.code_map import check_code_names, render_map_section, symbols
from CORE.context_governor import fit_prompt
from CORE.correction import build_correction_prompt
from CORE.skills import find_skill, format_skill_block
from CORE import sandbox

DEFAULT_FILENAME = "main.py"
MAX_CODE_CHARS = 20_000

# Runtime: timeout di esecuzione (GUI: il timeout e' successo) e cap stdout.
RUNTIME_TIMEOUT_S = 15
MAX_STDOUT_CHARS = 400

# Marker NAME=value nel testo del task: solo nomi MAIUSCOLI di >= 2 char
# (LEN=3, PALINDROMO=True, SOMMA=5000050000, TROVATO=12345). Esclude per
# design input tipo 'n=50' (minuscolo) e valori dentro liste/virgolette.
_MARKER_RE = re.compile(r"\b([A-Z][A-Z0-9_]{1,24})\s*=\s*([^\s,.;:)\]}]+)")
_MAX_MARKERS = 8

# Codice GUI: se contiene questi frammenti, il timeout del run e' il
# segno che il programma e' entrato nel loop eventi senza crash.
_GUI_HINTS = ("QApplication", "QGuiApplication", "app.exec", "mainloop", "Tk(")

# System prompt per la modalità diretta: vincolo SECCO sull'output +
# regole concrete contro i fallimenti semantici osservati nella suite
# (T3 elementi quottati, T4 punteggiatura, T5 match esatto, T9 range
# ridotto). Restano brevi e imperative: un 3B affoga nei discorsi lunghi.
SYSTEM_DIRECT = (
    "You are a code generator. Your response MUST START on the FIRST "
    "line with one fenced ```python code block containing the COMPLETE "
    "file content. NEVER write any text before or after the code block: "
    "no 'Okay', no explanations, no thinking, no notes.\n"
    "If a SKILL recipe is provided, follow it EXACTLY: fill ONLY the "
    "{{...}} placeholders and keep every other line unchanged. A "
    "{{...}} placeholder left in the code is a SYNTAX ERROR — replace "
    "EVERY one of them with real code.\n"
    "Rules:\n"
    "1. Implement EVERY function, method, class or exception the task "
    "names. Omit none.\n"
    "2. Use the EXACT numbers, names and ranges from the task. Never "
    "shrink the problem (from 1 to 100000 = sum(range(1, 100001))).\n"
    "3. Quoted items (even single letters like 'a') are STRING literals, "
    "never variable names.\n"
    "4. Palindromes: strip ALL punctuation AND spaces, lowercase.\n"
    "   Word counting: strip punctuation and lowercase, then split on "
    "spaces — NEVER join the words into one string.\n"
    "5. Searching a name means SUBSTRING match (e.g. 'Mario' matches "
    "'Mario Rossi') unless the task says exact equality.\n"
    "6. print() exactly the markers the task requests. If the task writes "
    "MARKER=value (e.g. OVERFLOW=ok), print that LITERAL value: the word "
    "written in the task (ok, True, 42…), never the exception message or "
    "a different text.\n"
    "7. NEVER use input(), stdin or any interactivity: the script runs "
    "non-interactively. Hard-code the example values from the task and "
    "print the results.\n"
    "8. Standard library only. If the task mentions Qt/PyQt/PySide, use "
    "PyQt6 imports (PyQt6.QtWidgets, PyQt6.QtCore, PyQt6.QtGui) — "
    "NEVER PyQt5 or PySide2.\n"
    "9. If the PROJECT MAP shows a class, use an INSTANCE "
    "(obj = Class(); obj.method()) — never call methods directly on "
    "the class itself."
)

_CODE_FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S | re.I)




def _strip_to_code_start(stripped: str) -> str:
    # Senza fence: cerco la prima riga che PUO' essere codice (import /
    # from / def / class / print( / @decoratore) e scarto la prosa prima
    # di essa. Le regex sono ancorate a inizio riga con spazio dopo la
    # keyword: "definitely…" NON matcha "def ".
    lines = stripped.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^(import |from |def |class |print\(|@)", line):
            if i > 0:
                return "\n".join(lines[i:])
            break
    return stripped
def _looks_like_python_code(stripped: str) -> bool:
    # Niente clausole con precedenza ambigua tipo `not x is False` —
    # il confronto resta esplicito e leggibile.
    return bool(
        stripped
        and (re.search(r"\b(import|def|class|from)\b", stripped)
             or re.search(r"\bprint\s*\(", stripped)
             or stripped.startswith(("#", "import ", "def ", "from ",
                                     "print ")))
    )
def extract_code(text: str) -> str:
    """Estrae il codice dalla risposta del modello.

    Preferisce il blocco rinchiuso piu' lungo (i modelli piccoli a volte
    aggiungono frammenti di esempio); se non ci sono fence ma il testo
    sembra codice puro, lo restituisce intiero — ma PRIMA tronca tutto
    cio' che precede la prima riga davvero-Python: i modelli piu' grandi
    a volte ignorano il system prompt e aprono con prosa ("Okay, let's
    tackle this problem..."), che altrimenti brucerebbe un tentativo di
    py_compile.
    """
    raw = str(text or "")
    blocks = _CODE_FENCE_RE.findall(raw)
    if blocks:
        best = max(blocks, key=len).strip("\n")
        return best[:MAX_CODE_CHARS]
    stripped = _strip_to_code_start(raw.strip())
    # Deve sembrare Python (keyword note o print).
    if _looks_like_python_code(stripped) and len(stripped) < MAX_CODE_CHARS:
        return stripped
    return ""


def verify_python(code: str) -> Optional[str]:
    """Verifica meccanica host-side: py_compile. None = OK, altrimenti errore."""
    import tempfile

    tmp = Path(tempfile.mkstemp(suffix=".py")[1])
    try:
        tmp.write_text(code, encoding="utf-8")
        py_compile.compile(str(tmp), doraise=True)
        return None
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


def extract_expected_markers(text: str) -> list[tuple[str, str]]:
    """Marker di output atteso (NAME=value) dal testo del task.

    Solo nomi MAIUSCOLI >= 2 char: cattura LEN=3, HAS=True, TROVATO=12345,
    OVERFLOW=ok, SOMMA=5000050000; esclude 'n=50' (input, minuscolo) e
    valori con punteggiatura di lista. Dedup, max _MAX_MARKERS.
    """
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for name, value in _MARKER_RE.findall(str(text or "")):
        if (name, value) not in seen:
            seen.add((name, value))
            out.append((name, value))
    return out[:_MAX_MARKERS]


def _normalize_eq(text: str) -> str:
    """'LEN= 3' → 'LEN=3': confronto robusto col marker (i modelli piccoli
    alternano `print("LEN=", x)` e `print(f"LEN={x}")`)."""
    return re.sub(r"\s*=\s*", "=", str(text or ""))


def suggest_fix_for_marker(missing_marker: str, code: str = "") -> str:
    """D1 — Diagnosi intelligente: suggerisce la riga di codice da
    aggiungere per un marker mancante.

    Es: "LEN=3" → "Aggiungi: print(f'LEN={len(coll)}') dopo le add()."
    Fail-open: se non riconosce il marker → suggerimento generico.
    """
    # Estrai il nome del marker (prima del =)
    name = missing_marker.split("=", 1)[0].strip().upper()
    # Suggerimenti per marker comuni
    suggestions = {
        "LEN": "print(f'LEN={len(coll)}')  # after add()",
        "HAS": "print(f'HAS={\"b\" in coll}')  # after add()",
        "SOMMA": "print(f'SOMMA={result}')  # after the computation",
        "MEDIANA": "print(f'MEDIANA={mediana}')  # after the computation",
        "MEDIA": "print(f'MEDIA={media}')  # after the computation",
        "COUNT": "print(f'COUNT={count}')  # after counting",
        "TOTALE": "print(f'TOTALE={total}')  # after summing",
        "RESULT": "print(f'RISULT={result}')  # after the computation",
        "VALORE": "print(f'VALORE={valore}')  # after the operation",
        "OVERFLOW": "print('OVERFLOW=ok')  # in the except block",
        "UNDERFLOW": "print('UNDERFLOW=ok')  # in the except block",
        "PALINDROMO": "print(f'PALINDROMO={is_palindromo(frase)}')",
        "TROVATO": "print(f'TROVATO={numero}')  # after the search",
        "TEMPO": "print(f'TEMPO={elapsed_ms}')  # after measuring",
        "TEST_PASSATI": "print(f'TEST_PASSATI={passed}')  # after the tests",
    }
    if name in suggestions:
        return f"Add: {suggestions[name]}"
    # Marker generico: suggerisci un print con il nome del marker
    return f"Add: print(f'{name}={{value}}')  # with the expected value"


def diagnose_logic_error(inp: str, expected: str, actual: str) -> str:
    """D2 — Diagnosi intelligente per errori di logica.

    Confronta input/expected/actual e suggerisce la causa probabile.
    Fail-open: se non riconosce il pattern → suggerimento generico.
    """
    inp = str(inp or "")
    expected = str(expected or "")
    actual = str(actual or "")
    # Pattern comuni di errore
    suggestions = []
    try:
        # Off-by-one: expected = actual ± 1
        try:
            e_val = float(expected)
            a_val = float(actual)
            if abs(e_val - a_val) == 1:
                suggestions.append(
                    "probable off-by-one error: check the range bounds "
                    "(use range(1, n+1) for 1..n)")
        except (ValueError, TypeError):
            pass

        # Lista vuota: expected non vuoto, actual vuoto
        if expected and not actual:
            suggestions.append(
                "empty output: the program prints nothing — verify "
                "that print() calls exist and are not conditional")

        # Valore troppo grande: somma doppia
        try:
            e_val = float(expected)
            a_val = float(actual)
            if a_val == e_val * 2 or a_val == e_val + e_val:
                suggestions.append(
                    "double value: probable double counting — verify "
                    "that duplicate elements are not added")
        except (ValueError, TypeError):
            pass

        # Stringa invece di numero
        if expected.isdigit() if expected else False and not (actual or "").isdigit():
            suggestions.append(
                "wrong type: expected a number, got a string — "
                "convert with int()/float()")

    except Exception:
        pass

    if suggestions:
        return " | ".join(suggestions)
    return ("check the logic: input=%s, expected=%s, got=%s"
            % (inp[:60], expected[:60], actual[:60]))



def _clean_ansi(text: str) -> str:
    # Python 3.13+ colora i traceback con ANSI: il correction prompt
    # deve restare pulito per un modello piccolo.
    return re.compile(r"\x1b\[[0-9;]*m").sub("", text or "")


def _missing_oracle_check(oracle_checks: list[str], stdout: str) -> Optional[str]:
    for check in oracle_checks:
        if check not in (stdout or ""):
            return check
    return None
def _missing_markers(markers: list[tuple[str, str]], stdout: str) -> list[str]:
    norm = _normalize_eq(stdout)
    missing = []
    for n, v in markers:
        # Marker con valore-variabile (singola lettera, es. TENTATIVO=n):
        # il modello stampa TENTATIVO=1, TENTATIVO=2... → confronto
        # per prefisso, non per valore letterale.
        if len(v) == 1 and v.isalpha():
            if not any(ln.strip().startswith(f"{n}=")
                       for ln in stdout.splitlines()):
                missing.append(f"{n}={v}")
        elif f"{n}={v}" not in norm:
            missing.append(f"{n}={v}")
    return missing
def _format_oracle_error(missing_check: str, stdout: str, code: str) -> str:
    """Formatta il messaggio di errore per oracle checks mancanti.

    Restituisce la stringa di errore compatta <= 400 char pronta per
    il correction prompt.
    """
    got = _normalize_eq(stdout)[:200] or "(empty)"
    fix = suggest_fix_for_marker(missing_check, code)
    fix_hint = fix if fix else ""
    return (f"RUNTIME ERROR: missing expected output: {missing_check}. "
            f"Got: {got}. "
            f"Hint: {fix_hint}")


def verify_runtime(code: str, out_path: Path,
                   expected_markers: Optional[list[tuple[str, str]]] = None,
                   oracle_checks: Optional[list[str]] = None,
                   timeout: int = RUNTIME_TIMEOUT_S,
                   python: Optional[str] = None) -> tuple[Optional[str], str]:
    """Esegue il programma generato e verifica l'output REALE.

    Fail su: ① exit ≠ 0 ② traceback in stderr ③ marker NAME=value attesi
    mancanti nel stdout (confronto normalizzato) ④ oracle_checks (sottostringhe
    che DEVONO apparire nel stdout, es. valori attesi non in formato marker).

    I marker sono quelli estratti dal testo del task: assenza di marker →
    solo exit/traceback + oracle_checks. I marker con valore-variabile
    (singola lettera, es. TENTATIVO=n) vengono confrontati per prefisso.

    GUI (QApplication/mainloop nel codice): il timeout E' il successo —
    significa che il programma e' entrato nel loop eventi senza crash.
    Il run parte sempre con cwd = cartella progetto (i file relativi
    scritti dal programma finiscono nel progetto) e QT offscreen.

    Returns:
        (error, stdout): error None = OK, altrimenti messaggio compatto
        (<= ~400 char) pronto per il correction prompt.
    """
    code_src = str(code or "")
    is_gui = any(hint in code_src for hint in _GUI_HINTS)
    python_cmd = python or sys.executable
    # Percorsi ASSOLUTI: il cwd del processo e' la cartella progetto —
    # con un path relativo il doppio incrocio genera project/../project…
    target = Path(out_path).resolve()
    project_root = target.parent
    mapped_python = (sandbox.python_executable()
                     if python_cmd == sys.executable or str(python_cmd).startswith(sys.prefix)
                     else str(python_cmd))
    mapped_target = f"{sandbox.WORKSPACE}/{target.name}"
    try:
        # SEC-05: esecuzione in sandbox (fail-closed).
        cmd, senv = sandbox.build_command(
            [mapped_python, mapped_target],
            project_root,
            extra_env={"QT_QPA_PLATFORM": "offscreen"},
            workdir=sandbox.WORKSPACE,
        )
        proc = subprocess.run(
            cmd, capture_output=True, text=True, errors="replace",
            timeout=timeout, cwd=str(project_root), env=senv)
    except sandbox.SandboxError as e:
        return f"RUNTIME ERROR: sandbox unavailable (fail closed): {e}", ""
    except subprocess.TimeoutExpired:
        if is_gui:
            return None, ""  # entrato nel loop eventi: successo
        return (f"RUNTIME ERROR: timeout after {timeout}s "
                "(infinite loop or waiting for input?)"), ""
    except Exception as e:  # permessi, interprete mancante, ...
        return f"RUNTIME ERROR: execution failed: {e}", ""

    stdout = _clean_ansi(proc.stdout or "")
    stderr = _clean_ansi(proc.stderr or "")
    if proc.returncode != 0 or "Traceback (most recent call last)" in stderr:
        tail = [ln for ln in stderr.splitlines() if ln.strip()][-3:]
        return (f"RUNTIME ERROR exit={proc.returncode}: "
                f"{' | '.join(tail)[:400]}"), stdout
    # Marker attesi presenti? (confronto con '=' normalizzato)
    missing = _missing_markers(expected_markers or [], stdout)
    if missing:
        got = _normalize_eq(stdout)[:200] or "(empty)"
        fixes = [suggest_fix_for_marker(m, code) for m in missing]
        fix_hint = " | ".join(fixes)
        return ("RUNTIME ERROR: missing expected output: "
                f"{', '.join(missing)}. Got: {got}. "
                f"Hint: {fix_hint}"), stdout
    # A1 — Oracle checks: sottostringhe che DEVONO apparire nel stdout
    # (es. valori attesi non in formato marker, o condizioni specifiche).
    # Ogni check è una stringa; se manca → reject con messaggio mirato.
    missing_check = _missing_oracle_check(oracle_checks or [], stdout)
    if missing_check is not None:
        return _format_oracle_error(missing_check, stdout, code), stdout
    return None, stdout

def _handle_subprocess_result(proc, is_gui: bool, timeout: int) -> tuple[Optional[str], str]:
    """Gestisce l'output di un subprocess.run: pulizia ANSI, controllo returncode.

    Restituisce (error, stdout) compatibili con il formato di verify_runtime.
    Fail-open: in caso di errori restituisce messaggio compatto <= 400 char.
    """
    stdout = _clean_ansi(proc.stdout or "")
    stderr = _clean_ansi(proc.stderr or "")
    if proc.returncode != 0 or "Traceback (most recent call last)" in stderr:
        tail = [ln for ln in stderr.splitlines() if ln.strip()][-3:]
        return (f"RUNTIME ERROR exit={proc.returncode}: "
                f"{' | '.join(tail)[:400]}"), stdout
    return None, stdout



def _build_direct_prompt(title: str, description: str,
                         skill_block: str, map_section: str = "") -> str:
    """Prompt diretto: task + (skill se presente) + (mappa progetto) +
    regole di output."""
    # La description puo' essere fresca oppure un correction prompt di un
    # retry gia' fatto dal dispatcher: lo riconosciamo dalle sue sezioni
    # (in quel caso va incluso per intero, non rinchiudo in DESCRIPTION).
    is_correction = any(
        marker in description
        for marker in ("## ERROR", "## SKILL", "## PREVIOUS"))
    parts = [f"## TASK\n{title}"]
    if description and not is_correction:
        parts += [f"\n## DESCRIPTION\n{description[:500]}"]
    elif description:
        # Retry: la description e' un correction prompt completo
        parts += [f"\n{description[:2500]}"]
    if skill_block:
        parts += [f"\n{skill_block}"]
    if map_section:
        parts += [f"\n{map_section}"]
    parts += [
        "\n## OUTPUT RULES\n"
        "- Output ONE fenced code block (```python ... ```) with the "
        "COMPLETE file content.\n"
        "- No explanations before or after the code block.\n"
        "- Fill ONLY the {{...}} placeholders; keep every other line "
        "unchanged.\n"
    ]
    return "\n".join(parts)


def _default_client(cfg=None):
    """ModelClient dalla config (chiavi [models.*] del toml); cfg
    opzionale per riusare quella già caricata dal routing."""
    import logging

    from CORE.ollama_client import ModelClient
    from CORE.orchestrator import load_config

    return ModelClient(cfg if cfg is not None else load_config(),
                       logging.getLogger("skill_executor"))


def _is_real_client(client) -> bool:
    """True se il client è None (CLI) o il ModelClient reale (worker
    GUI) → routing attivo. Un client finto (test) lo spegne: i test
    devono restare deterministici."""
    if client is None:
        return True
    try:
        from CORE.ollama_client import ModelClient
        return isinstance(client, ModelClient)
    except Exception:
        return False


def run_direct(task: dict, project_root: str,
               model_key: str = "worker_coder",
               client=None,
               max_retries: int = 3,
               filename: str = DEFAULT_FILENAME,
               enable_routing: Optional[bool] = None,
               oracle_checks: Optional[list[str]] = None,
               behavioral_check: bool = False,
               clarify: bool = False,
               ask_fn=None) -> dict:
    """Esegue il task in modalita' diretta (modello SENZA tool).

    Args:
        task: dict con almeno 'title' (e opzionale 'description'; se la
            description e' un correction prompt di un retry, viene usata
            come prompt di correzione iniziale).
        project_root: cartella progetto dove scrivere il file.
        model_key: chiave in [models.*] di CONFIG/config.toml.
        client: ModelClient iniettabile; default auto-costruito. Con
            client None o ModelClient REALE il routing e' attivo
            (Fasi 6-7); con un client finto (test) resta OFF.
        max_retries: tentativi totali (generazione + correzioni).
        filename: file di output (default main.py, come le skill).
        enable_routing: forzatura esplicita del routing; None = auto.

    Returns:
        dict {ok, path, attempts, error, model, route?, code?, history}
        — mai solleva. `model` = chiave effettivamente usata (dopo il
        routing), `route` = decisione leggibile (solo live).
    """
    title = str(task.get("title", ""))
    description = str(task.get("description", ""))

    # Q6 — Chiarimento interattivo: se il task è ambiguo e clarify=True,
    # rileva le domande e arricchisce il task con le risposte (se
    # disponibili). Fail-open: se non c'è ask_fn, procede senza.
    if clarify:
        try:
            from CORE.clarifier import detect_ambiguity
            qs = detect_ambiguity(title, description)
            if qs and ask_fn is not None:
                from CORE.clarifier import clarify_loop
                result = clarify_loop(title, description, ask_fn=ask_fn)
                title = result.enriched_title
                description = result.enriched_description
            elif qs:
                # Nessun ask_fn: logga l'ambiguità e procedi
                logging.getLogger("skill_executor").info(
                    "[clarifier] task ambiguo, %d domande non risolte: %s",
                    len(qs), [q.id for q in qs])
        except Exception:
            pass  # fail-open

    root = Path(project_root)
    out_path = root / filename

    # 🆕 Routing per complessità + IMPATTO (Fasi 6-7): livello = max
    # (keyword, grafo del code_map), con isteresi. Il risultato dice
    # QUALE modello ha lavorato e PERCHÉ (route).
    if enable_routing is None:
        enable_routing = _is_real_client(client)
    used_model = model_key
    route_reason = ""
    cfg = None
    if enable_routing:
        log = logging.getLogger("skill_executor")
        try:
            from CORE.orchestrator import load_config
            cfg = load_config()
        except Exception:
            cfg = None
        try:
            from CORE import model_knowledge as mk
            from CORE.routing import route_model_key
            installed = mk.installed_names()
            used_model, _level, route_reason = route_model_key(
                title, description, cfg, model_key, installed,
                project_root=str(root), exclude_files={filename})
            log.info("[routing] %s", route_reason)
        except Exception:
            route_reason = ""  # fail-open: resta il modello base
    client = client if client is not None else _default_client(cfg)

    # Skill solo se il task e' fresco: in retry la description contiene
    # gia' la skill (correction.py la re-inietta) — niente duplicati.
    is_fresh = "## SKILL" not in description
    skill_block = ""
    if is_fresh:
        try:
            sk = find_skill(title, description)
            if sk is not None:
                skill_block = format_skill_block(sk)
        except Exception:
            skill_block = ""  # fail-open

    # Marker di output attesi (NAME=value): estratti dal task FRESCO
    # (in retry la description e' il correction prompt, che contiene
    # comunque il task originale — userei doppioni: resta il titolo).
    expected_markers = extract_expected_markers(
        f"{title}\n{description}" if is_fresh else title)

    # 🆕 Mappa del codice del progetto (AST → SQLite): simboli esistenti
    # nel prompt + arricchimento degli errori statici. Fail-open totale.
    # Per py-arch-decision la mappa confonde (il modello ricicla simboli
    # esistenti invece di seguire il template del pattern scelto).
    try:
        _skip = (sk is not None and (
            getattr(sk, "get", lambda k, d=None: d)("id", "").startswith("py-refactor-")
            or getattr(sk, "get", lambda k, d=None: d)("id", "") == "py-arch-decision"
        ))
        if _skip:
            map_section = ""
        else:
            map_section = render_map_section(root, exclude_files={filename})
    except Exception:
        map_section = ""

    # A2 — Diff semantico: snapshot del comportamento pre-revisione.
    _snap = None
    if behavioral_check:
        try:
            from CORE import behavioral_diff as _bd
            _snap = _bd.load_snapshot(out_path)
            if _snap is None and out_path.exists():
                _snap = _bd.snapshot(out_path, [""])
                _bd.save_snapshot(out_path, _snap)
        except Exception:
            _snap = None

    attempts = 0
    error: Optional[str] = None
    code = ""
    previous_correction = ""
    last_stdout = ""
    history: list[dict] = []

    while attempts < max(1, max_retries):
        attempts += 1
        if error:
            # l'errore e' quello dell'attempt precedente: lo registro
            # con il numero dell'attempt che l'ha prodotto
            history.append({"attempt": attempts - 1,
                            "error": str(error)[:200]})
        if error:
            prompt = build_correction_prompt(
                title, code, error, previous_prompt=previous_correction,
                direct=True)
            previous_correction = prompt
        else:
            prompt = _build_direct_prompt(title, description, skill_block,
                                          map_section)
        governed = fit_prompt(
            prompt, SYSTEM_DIRECT, models=client, model_key=used_model)
        if not governed.ok:
            logging.getLogger("skill_executor").warning(
                "direct prompt bloccato dal Context Governor: %s",
                governed.reason)
            return {"ok": False, "path": str(out_path), "attempts": attempts,
                    "error": f"context budget exceeded: {governed.reason}",
                    "model": used_model, "route": route_reason,
                    "code": code[:MAX_CODE_CHARS],
                    "stdout": last_stdout[:MAX_STDOUT_CHARS],
                    "history": history}
        prompt = governed.prompt
        try:
            text = client.call(used_model, prompt, system=SYSTEM_DIRECT)
        except Exception as e:
            return {"ok": False, "path": None, "attempts": attempts,
                    "error": f"LLM call failed: {e}", "model": used_model,
                    "route": route_reason, "history": history}
        code = extract_code(text)
        if not code:
            error = "Response contained no usable code block."
            continue
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            # newline finale: i fenced block arrivano senza \n di coda
            out_path.write_text(
                code if code.endswith("\n") else code + "\n",
                encoding="utf-8")
        except Exception as e:
            return {"ok": False, "path": str(out_path), "attempts": attempts,
                    "error": f"write failed: {e}", "model": used_model,
                    "route": route_reason, "history": history}
        error = verify_python(code)
        if error is not None:
            continue  # errore di compilazione → correction prompt
        # 🆕 Gate STATICO dei nomi: i NameError latenti (variabile mai
        # creata, refuso) vengono beccati SENZA eseguire, con i simboli
        # reali del progetto come suggerimento di correzione.
        try:
            unknown = check_code_names(code)
        except Exception:
            unknown = []
        if unknown:
            avail = ""
            try:
                names = sorted({s["name"] for s in symbols(root)})
                if names:
                    avail = (f" Simboli disponibili nel progetto: "
                             f"{', '.join(names[:12])}.")
            except Exception:
                pass
            error = ("STATIC CHECK: names used but never defined/imported: "
                     + ", ".join(f"{n} (line {ln})" for n, ln in unknown)
                     + "." + avail
                     + " Define them or fix the name.")
            continue
        # Gate RUNTIME (Fase 3): il programma viene ESEGUITO. Vedra' i
        # crash rimasti e l'output sbagliato che py_compile non vede.
        runtime_error, last_stdout = verify_runtime(
            code, out_path, expected_markers=expected_markers,
            oracle_checks=oracle_checks)
        # A2 — Verifica comportamentale post-generazione
        if runtime_error is None and behavioral_check and _snap is not None:
            try:
                from CORE import behavioral_diff as _bd
                _ok, _diff = _bd.verify(out_path, _snap)
                if not _ok:
                    runtime_error = _diff
            except Exception:
                pass  # fail-open

        # G2 — traccia l'uso della skill su successo (per auto-approvazione)
        if runtime_error is None and skill_block:
            try:
                from CORE import skill_proposer as _sp
                _sp.record_skill_usage(getattr(sk, "get", lambda k, d=None: d)("id", "unknown") if sk else "unknown", True)
            except Exception:
                pass

        if runtime_error is None:
            return {"ok": True, "path": str(out_path), "attempts": attempts,
                    "error": None, "model": used_model,
                    "route": route_reason,
                    "code": code[:MAX_CODE_CHARS],
                    "stdout": last_stdout[:MAX_STDOUT_CHARS],
                    "history": history}
        error = runtime_error
        # fallimento runtime → il loop rientra con il correction prompt

    # M8 — memoria dei fallimenti → skill suggerite: classifica il
    # fallimento e, se la firma raggiunge la soglia, genera una bozza
    # di skill in state/skill_proposals/ (approvazione via CLI/GUI).
    # Fail-open: un errore qui non blocca mai il risultato del task.
    try:
        from CORE import skill_proposer as _sp
        _title = str(task.get("title", ""))
        _sig = _sp.classify_failure(str(error or ""), str(code or ""))
        _sp.record_failure(_sig, _title, str(error or ""))
    except Exception:
        pass

    return {"ok": False, "path": str(out_path), "attempts": attempts,
            "error": error, "model": used_model, "route": route_reason,
            "code": code[:MAX_CODE_CHARS],
            "stdout": last_stdout[:MAX_STDOUT_CHARS], "history": history}


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser(
        description="Direct generation with skill (LLM without tool)")
    ap.add_argument("task", help="Titolo/descrizione del task")
    ap.add_argument("--project", default="project/PR_TEST_progetto",
                    help="Cartella progetto di destinazione")
    ap.add_argument("--model", default="worker_coder",
                    help="Chiave modello in CONFIG/config.toml [models.*]")
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--filename", default=DEFAULT_FILENAME)
    args = ap.parse_args()

    res = run_direct({"title": args.task}, args.project,
                     model_key=args.model, max_retries=args.max_retries,
                     filename=args.filename)
    print(json.dumps({k: v for k, v in res.items() if k != "code"},
                     indent=2, ensure_ascii=False))
    sys.exit(0 if res["ok"] else 1)
