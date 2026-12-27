#!/usr/bin/env python3
"""Rigenera RAG/DOCS/grafici/miglioramenti.svg — Reality Check SVG.
Zero LLM, deterministico, offline. La scheda preferisce numeri verificabili a
freccia verso l'alto. Valori storici sono marcati come storici; numeri di test
correnti sono quelli registrati in questa sessione. Regenera:
    .venv/bin/python tools/gen_grafici.py
Contatori repo-derived: skill, tool, meccanismi documentati, docstring.
Dati progetto verificati separatamente in BENCH / SENIOR / MIGLIORAMENTI.
"""
from __future__ import annotations
import re
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape
import sys
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / "RAG" / "DOCS" / "grafici" / "miglioramenti.svg"
SKILLS_DIR = ROOT / ".opencode" / "skill"
W = 1200
MARGIN = 36
FONT = "Inter, DejaVu Sans, sans-serif"
# Brutal honesty palette — niente verde finto.
INK = "#0f172a"
MUTED = "#64748b"
PAPER = "#f8fafc"
CARD = "#ffffff"
BORDER = "#dbe4ef"
RED = "#dc2626"
ORANGE = "#f59e0b"
BLUE = "#2563eb"
CYAN = "#0891b2"
GREEN = "#16a34a"
PURPLE = "#9333ea"
SLATE = "#334155"
CURRENT_VERIFIED_DATE = "2026-12-25"
CURRENT_HEAD = "203a638 (main) + update grafici"
TARGETED_PASSED = 140
GUI_PROBE_PASSED = 10
D2_CURRENT = 3
D2_REQUIRED_RUNS = 3
D2_REQUIRED_CASES = 6
D2_TOTAL_CASES = 11
D2_GUI_REQUIRED = 2
D2_GUI_TOTAL = 3
D2_HISTORICAL_BEST = 10
S0_RUN = {
    "passed": 7,
    "total": 11,
    "gui_passed": 1,
    "gui_total": 3,
    "aborted": False,
    "started_at": "2026-12-10T15:27:28+00:00",
    "thermal_max_c": 60.0,
}
S1_SUBSET = {
    "passed": 2,
    "total": 4,
    "gui_passed": 1,
    "gui_total": 2,
    "cases": [
        ("eval-gui-02", True, "workspace isolato + refs · marker QVBoxLayout"),
        ("eval-api-01", True, "ref TaskQueue multi-modulo · marker TaskQueue"),
        ("eval-gui-03", False, "marker `pyqtSignal` assente"),
        ("eval-refactor-01", False, "marker sì, `attempts=3` (>1)"),
    ],
}
FULL_BASELINE = {
    "passed": 1749,
    "failed": 0,
    "errors": 0,
    "skipped": 3,
    "xfailed": 1,
    "subtests": 1080,
    "commit": "2026-12-25 (exit 0)",
    "duration": "57m23s",
    "label": "Full suite · green (2026-12-25)",
}
S0_PASSED_CASES = [
    "eval-gui-01", "eval-minimal-01", "eval-minimal-02", "eval-api-02",
    "eval-memory-01", "eval-arch-01", "eval-slot-01",
]
KNOWN_FAILURES = [
    "Sysadmin live: 9/10 (post-B) — residuo sys-fix-02; D2-sys 10/10 x3 marker-based, verify sys-safe-01 FAIL (stub).",
    "Radar per-casistica: valori 0–4 prudenti con evidenza; assi senza run dedicate restano indicativi.",
    "Hardening residuo: preflight/audit log/escalation sysadmin e follow-up mirati non ancora implementati.",
]
FIXED_S1 = [
    "test_attest_rpm — fixed: `now` propagato a gate e lettura.",
    "test_cycle47_furbate — fixed: config 120 s, test non pinna 60.",
    "test_cycle57_test_generation — fixed: path relativo dentro `tests/`.",
    "test_validate_refs — fixed: ref multi-modulo `CORE.orchestrator` + `CORE.task_queue`.",
    "test_gui_templates + test_labels_delete_sort — fixed: fixture `qapp` ripristinata.",
    "Qt qapp / QComboBox — 12 targeted pass, poi full suite verde.",
    "timestamp / freshness — `attest(now=...)` deterministico, 34 targeted pass.",
    "test_keys — `code task` apre `coda`; tab dirette fuori dalle card.",
    "test_user_workflow — card + tab dirette allineati; 31 passed.",
    "test_clarifier_gui_bridge — attesa Event-based; 10/10 stabile sotto carico.",
]
PROVEN = [
    "D4 verde: 10/11,10/11,10/11 GUI 3/3x3 (203337Z_6a7eba9), nessuna violazione/warning.",
    "C5 ON/OFF harness: OFF 6/10 vs ON 9/10 (+30pp), repeat +10pp, nessuna regressione.",
    "S6 sysadmin: baseline 7/10 -> 9/10 (leva1+levaB), L2 guard + test; D2-sys 3 run 10/10 x3 (marker-based).",
    "Thermal evidence JSON: temp_max_observed_c + cooldown_observations (no gate change) + test.",
    "Full suite 2026-12-25: 1749 passed, 3 skipped, 1 xfailed, 1080 subtests (exit 0).",
    "Guardrail verificati (WRITE_FIRST/retry/breaker/patch_code/verify_file_contains) + circuit breaker `22cd34b`.",
    "S1 harness eval isolato (`data/state/eval_workspaces`), refs copiati read-only.",
    "Registry certificati + 6 skill routing (11 test) e preferenze SQLite (44 test).",
]
GAPS = [
    "Eval matematica verticale non esiste; la verticalizzazione è dichiarata, non misurata.",
    "Valori radar per-casistica: prudenti; assi senza evidenza nuova restano indicativi.",
    "Clarifier: trigger keyword regex + QInputDialog; falsi positivi/UX ancora possibili (non rimisurati qui).",
    "Coverage verticale != copertura universale: domini non misurati non vanno dichiarati verdi.",
    "JS web/desktop, PHP, CMS, Django, mobile: checklist/backlog; nessun runtime framework verificato.",
    "Sysadmin: verify_command sys-safe-01 FAIL (main.py stub); preflight/audit/escalation non implementati.",
    "Certificazioni: skill di routing + registry; nessuna preparazione esame misurata.",
    "Multimodal e verifica live preferenze: backlog, non implementati.",
]
ROADMAP = [
    "1. Mantenere D2/D4 verdi: 3 consecutive valid runs, same profile, ≥6/11 e GUI ≥2/3; `evals/cases.json` intatto.",
    "2. Sysadmin: chiudere verifica semantica (verify_command) e preflight/audit; leva solo generale + misura.",
    "3. Grafici/doc: mantenere generatori e SVG allineati all'evidenza (no numeri storici come current).",
    "4. Clarifier/GUI: migliorare solo con triage+test+misura (no claim senza run).",
    "5. Nuove verticali: aggiungere eval dedicate prima di dichiarare supporto.",
    "6. Certificazioni: piano in RAG/DOCS/CERTIFICATIONS_PLAN.md; nessuna preparazione esame dichiarata.",
]


def skill_count() -> int:
    """Numero di skill operative nel repo (SKILL.md)."""
    return len(list(SKILLS_DIR.glob("*/SKILL.md")))


def auto_skill_count() -> int:
    """Skill con parole chiave per l'attivazione automatica in Chat."""
    try:
        from CORE.auto_skill import KEYWORDS
        return len(KEYWORDS)
    except Exception:
        return 0


def auto_tool_count() -> int:
    """Tool con parole chiave per l'attivazione automatica in Chat."""
    try:
        from CORE.auto_tool import TOOL_KEYWORDS
        return len(TOOL_KEYWORDS)
    except Exception:
        return 0


def tool_count() -> int:
    """Numero di tool selezionabili nel banco Chat."""
    try:
        from CORE.tools import TOOL_SIGNATURES
        return len(TOOL_SIGNATURES)
    except Exception:
        return 30


def label_count() -> int:
    """Numero di etichette di default."""
    try:
        from CORE.labels import DEFAULT_LABELS
        return len(DEFAULT_LABELS)
    except Exception:
        return 17


def cloud_provider_count() -> int:
    """Provider cloud gratuiti supportati dal banco di test."""
    try:
        from CORE.cloud_client import PROVIDERS
        return len(PROVIDERS)
    except Exception:
        return 3


def missing_docstring_count() -> int:
    """File .py in CORE/GUI/tools senza docstring di modulo (goal: 0)."""
    import ast
    count = 0
    for base in ("CORE", "GUI", "tools"):
        for path in sorted((ROOT / base).glob("*.py")):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            if ast.get_docstring(tree) is None:
                count += 1
    return count


def latest_cycle() -> int:
    """Cycle più alto registrato in RAG/DOCS/IMPLEMENTED.md (fail-open: 0)."""
    try:
        text = (ROOT / "RAG" / "DOCS" / "IMPLEMENTED.md").read_text(encoding="utf-8")
    except OSError:
        return 0
    cycles = [int(n) for n in re.findall(
        r"(?im)^#{1,3}\s*Cycle\s+(\d+)", text)]
    return max(cycles) if cycles else 0


def mechanism_count() -> int:
    """Meccanismi documentati; documentati NON significa verificati runtime."""
    try:
        text = (ROOT / "RAG" / "DOCS" / "MIGLIORAMENTI.md").read_text(
            encoding="utf-8")
    except OSError:
        return 0
    try:
        section_b = text.split("## B. ", 1)[1].split("\n---\n", 1)[0]
    except IndexError:
        section_b = ""
    numbered = sum(1 for line in section_b.splitlines()
                   if re.match(r"^\|\s*\d+\s*\|", line))
    recent_rows = 0
    for part in re.split(r"(?m)^### Novità 2026-", text)[1:]:
        section = part.split("\n---\n", 1)[0].split("\n## ", 1)[0]
        rows = [line for line in section.splitlines() if line.startswith("|")]
        recent_rows += max(0, len(rows) - 2)
    return numbered + recent_rows
MECHANISMS = mechanism_count()


def _t(x: int | float, y: int | float, value: object, *, size: int = 14,
       fill: str = INK, weight: int | str = 400, anchor: str = "start",
       extra: str = "") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" '
            f'font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}"{extra}>{escape(str(value))}</text>')


def _paragraph(x: int | float, y: int | float, value: str, *, width_chars: int,
               size: int = 13, fill: str = MUTED, leading: int = 18,
               max_lines: int = 99, weight: int | str = 400) -> tuple[str, int]:
    lines = textwrap.wrap(str(value), width=max(12, width_chars)) or [""]
    lines = lines[:max_lines]
    if len(textwrap.wrap(str(value), width=max(12, width_chars))) > max_lines:
        lines[-1] = lines[-1].rstrip(" .…") + "…"
    parts = []
    for i, line in enumerate(lines):
        parts.append(_t(x, y + i * leading, line, size=size, fill=fill,
                        weight=weight))
    return "\n".join(parts), len(lines) * leading


def _panel(x: int, y: int, w: int, h: int, *, fill: str = CARD,
           stroke: str = BORDER, radius: int = 14, shadow: bool = False) -> str:
    shadow_attr = ""  # Inkscape non supporta feDropShadow; attractive senza warning.
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1"{shadow_attr}/>')


def _pill(x: int, y: int, w: int, h: int, label: str, color: str, *,
          fill: str = CARD) -> str:
    return "\n".join([
        _panel(x, y, w, h, fill=fill, stroke=color, radius=h // 2),
        _t(x + w / 2, y + h * 0.68, label, size=12, fill=color,
           weight=700, anchor="middle"),
    ])


def _metric(x: int, y: int, w: int, h: int, value: str, label: str,
            note: str, color: str) -> str:
    value_size = 30 if len(value) <= 8 else 23
    parts = [
        _panel(x, y, w, h, shadow=True),
        f'<rect x="{x}" y="{y}" width="5" height="{h}" rx="3" fill="{color}"/>',
        _t(x + 18, y + 38, value, size=value_size, fill=color, weight=800),
        _t(x + 18, y + 64, label, size=14, fill=INK, weight=700),
    ]
    p, _used = _paragraph(x + 18, y + 84, note, width_chars=max(18, w // 8),
                          size=11, leading=14, max_lines=2)
    parts.append(p)
    return "\n".join(parts)


def _section_header(y: int, title: str, subtitle: str, color: str = BLUE) -> tuple[str, int]:
    parts = [
        f'<rect x="{MARGIN}" y="{y + 4}" width="5" height="24" rx="2" fill="{color}"/>',
        _t(MARGIN + 14, y + 23, title, size=20, fill=INK, weight=800),
    ]
    p, used = _paragraph(MARGIN + 14, y + 43, subtitle,
                         width_chars=115, size=12, leading=16, max_lines=2)
    parts.append(p)
    return "\n".join(parts), y + 52 + (used if subtitle else 0)


def _hbar(y: int, label: str, value: int, maximum: int, color: str,
          note: str) -> tuple[str, int]:
    x0 = 250
    x1 = W - MARGIN - 120
    value = max(0, int(value))
    maximum = max(1, int(maximum))
    ratio = min(1.0, value / maximum)
    width = int((x1 - x0) * ratio)
    value_label = f"{value}/{maximum}"
    parts = [
        _t(MARGIN + 8, y + 17, label, size=13, fill=SLATE, weight=600),
        _panel(x0, y + 3, x1 - x0, 18, fill="#eef2f7", stroke="none", radius=5),
        _panel(x0, y + 3, max(3, width), 18, fill=color, stroke="none", radius=5)
        if width > 0 else "",
        _t(x1 + 12, y + 17, value_label, size=12, fill=INK, weight=800),
        _t(x0, y + 34, note, size=11, fill=MUTED),
    ]
    return "\n".join(p for p in parts if p), y + 52


def radar_section(axes, oggi, goal, cx, cy, R, top, title, subtitle, senior=None):
    """Grafico a ragnatela: capacità 0–4 per asse, current/goal/senior."""
    import math
    n = len(axes)
    if n == 0:
        return "", top + 30
    parts = [_t(MARGIN, top, title, size=16, fill=INK, weight=800)]
    if subtitle:
        p, _used = _paragraph(MARGIN, top + 20, subtitle,
                              width_chars=115, size=12, leading=16,
                              max_lines=2, fill=MUTED)
        parts.append(p)

    def pt(k, v):
        ang = math.radians(-90 + k * (360 / n))
        r = R * v / 4
        return cx + r * math.cos(ang), cy + r * math.sin(ang)

    for gv in range(1, 5):
        ring = " ".join(
            f"{px:.1f},{py:.1f}" for px, py in (pt(k, gv) for k in range(n)))
        parts.append(f'<polygon points="{ring}" fill="none" '
                     f'stroke="{BORDER}" stroke-width="1"/>')
    for k in range(n):
        px, py = pt(k, 4)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{px:.1f}" '
                     f'y2="{py:.1f}" stroke="{BORDER}" stroke-width="1"/>')
        lx, ly = pt(k, 4.75)
        anchor = "middle"
        if lx > cx + 10:
            anchor = "start"
        elif lx < cx - 10:
            anchor = "end"
        dy = 4 if abs(ly - cy) < R * 0.9 else (12 if ly < cy else 16)
        label_size = 9 if n > 18 else 11
        parts.append(_t(lx, ly + dy, axes[k], size=label_size, fill=SLATE,
                        anchor=anchor))

    def poly(vals, fill, stroke, dash="", width="2", opacity="1"):
        pts = " ".join(
            f"{px:.1f},{py:.1f}" for px, py in
            (pt(k, vals[k]) for k in range(n)))
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        return (f'<polygon points="{pts}" fill="{fill}" '
                f'fill-opacity="0.25" stroke="{stroke}" stroke-width="{width}"'
                f'{extra} stroke-opacity="{opacity}"/>')

    if senior is not None:
        parts.append(poly(senior, PURPLE, PURPLE, dash="2,3",
                          width="1.5", opacity="0.9"))
    parts.append(poly(goal, GREEN, GREEN, dash="6,4"))
    parts.append(poly(oggi, BLUE, BLUE, width="2.5"))
    for k in range(n):
        px, py = pt(k, oggi[k])
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.5" '
                     f'fill="{BLUE}"/>')

    ly = cy + R + 52
    parts.append(_panel(cx - 200, ly, 12, 12, fill=BLUE, stroke=BLUE, radius=2))
    parts.append(_t(cx - 182, ly + 10, "Junior (oggi/misurato)", size=11, fill=MUTED))
    parts.append(_panel(cx - 40, ly + 4, 12, 12, fill=GREEN, stroke=GREEN, radius=2))
    parts.append(_t(cx - 22, ly + 14, "Middle (target)", size=11, fill=MUTED))
    if senior is not None:
        parts.append(_panel(cx + 118, ly + 4, 12, 12, fill=PURPLE, stroke=PURPLE, radius=2))
        parts.append(_t(cx + 136, ly + 14, "Senior (target)", size=11, fill=MUTED))
    return "\n".join(parts), ly + 30


CMS_NAMES = [
    "WordPress", "Drupal", "Joomla", "TYPO3", "Magento", "PrestaShop",
    "Shopware", "Laravel", "Filament", "Livewire", "Inertia", "Symfony",
    "Slim", "Statamic", "Craft", "October",
]
JS_FRAMEWORKS = [
    "React", "Next.js", "Remix", "React Router", "TanStack", "Vue",
    "Nuxt", "Svelte", "SvelteKit", "Solid", "Astro", "Angular", "Lit",
    "Preact", "Qwik",
]
JS_DESKTOP = ["Electron", "Tauri", "NW.js"]
MOBILE_PLATFORMS = [
    "Android", "iOS", "Kotlin + Jetpack Compose", "Swift + SwiftUI",
    "React Native", "Flutter", "Dart", "Capacitor", "Ionic",
    "Tauri Mobile", "PWA",
]
LANGUAGES = [
    "Python", "JavaScript", "TypeScript", "PHP", "SQL", "Kotlin", "Swift",
    "Dart", "HTML", "CSS",
]
DJANGO_COMPONENTS = [
    "Django", "Django ORM", "Django Admin", "DRF", "Django Forms",
    "Django Templates", "HTMX", "Hotwire Turbo", "Stimulus",
    "Django components", "Tailwind", "Bootstrap", "Vite", "esbuild",
]
# PHP/CMS details are covered by BP_PHP/BP_CMS + verified backlog; no runtime.

CORE_RADAR_AXES = [
    "Task GUI (creazione)", "Mobile iOS/Android", "Modifiche minime",
    "Refactoring mecc.", "Gate / verifica", "Fedeltà API",
    "Pianificazione (C5)", "Chiarimenti ambigui", "Architettura",
    "Memoria / contesto",
]
CORE_RADAR_CURRENT = [3, 2, 3, 2, 3, 3, 3, 2, 3, 3]
CORE_RADAR_GOAL = [3, 3, 3, 4, 4, 4, 3, 3, 3, 4]
CORE_RADAR_SENIOR = [4] * len(CORE_RADAR_AXES)

SYSADMIN_RADAR_AXES = [
    "Diagnosi L0", "Fix L1 + verifica", "Guardrail L2",
    "Preflight/dry-run", "Audit log comandi", "Evidence pack",
    "Escalation modello",
]
SYSADMIN_RADAR_CURRENT = [3, 2, 3, 0, 0, 1, 1]
SYSADMIN_RADAR_GOAL = [3] * len(SYSADMIN_RADAR_AXES)
SYSADMIN_RADAR_SENIOR = [4] * len(SYSADMIN_RADAR_AXES)

RADAR_EVIDENCE = [
    "GUI: D2/D4 verde 10/11 x3, GUI 3/3 x3 (203337Z_6a7eba9), nessuna violazione/warning.",
    "API: eval-api-01/02 3/3 PASS post-fix ref (2026-12-18); in D4 restano variabili (1 FAIL per run).",
    "Refactor: eval-refactor-01 PASS 3/3 in D4; P2 variabilità 0/3 (r1-r3) -> valore prudente 2/4.",
    "Planner: C5 ON 9/10 vs OFF 6/10 (+30pp), repeat +10pp, nessuna regressione; c5-09 fail in entrambi.",
    "Sysadmin: D2-sys 3 run 10/10, suite-safe 10/10 x3; marker-based, verify sys-safe-01 FAIL (stub).",
    "Chiarimenti: preferenze SQLite + clarifier mirror (44 test); iniezione solo occurrences>=2; live da fare.",
    "Mobile: solo scaffold SwiftUI/Kotlin Compose + BP_ANDROID_IOS; nessuna build SDK verificata.",
    "Web/JS: BP_JS_WEB checklist, nessuno scaffold/runtime verificato; valori 1/4 indicativi.",
    "CMS: BP_CMS + BP_PHP checklist; nessun runtime CMS/PHP verificato.",
    "Django: BP_DJANGO checklist/backlog; nessun runtime Django/DRF verificato.",
    "Linguaggi: Python 4 (suite 1749 + Qt6 + SQLite); SQL 2 (DB preferenze, 44 test); HTML/CSS no runtime.",
]


def _render_spider(y: int, title: str, subtitle: str, axes: list[str], *,
                   current=None, goal=None, senior=None, radius: int = 155):
    n = len(axes)
    current_values = [1] * n if current is None else current
    goal_values = [3] * n if goal is None else goal
    senior_values = [4] * n if senior is None else senior
    s, new_y = radar_section(
        axes, current_values, goal_values, W // 2, y + radius + 92,
        radius, y, title, subtitle, senior=senior_values,
    )
    return s, new_y + 12


def _list_section(y: int, title: str, subtitle: str, items: list[str],
                  color: str, *, two_columns: bool = False) -> tuple[str, int]:
    s, y = _section_header(y, title, subtitle, color)
    parts = [s]
    if two_columns:
        col_w = (W - 2 * MARGIN - 18) // 2
        for i, item in enumerate(items):
            col = i % 2
            row = i // 2
            x = MARGIN + col * (col_w + 18)
            yy = y + row * 58
            parts.append(_panel(x, yy, col_w, 48, fill="#ffffff", stroke=BORDER, radius=10))
            p, _used = _paragraph(x + 12, yy + 18, item, width_chars=max(28, col_w // 8),
                                  size=12, leading=15, max_lines=2, fill=SLATE)
            parts.append(p)
        y += ((len(items) + 1) // 2) * 58 + 12
    else:
        for item in items:
            # bullet + wrapped item
            cleaned = item
            p, used = _paragraph(MARGIN + 26, y + 14, cleaned,
                                 width_chars=112, size=13, leading=18,
                                 max_lines=3, fill=SLATE)
            parts.append(f'<circle cx="{MARGIN + 10}" cy="{y + 8}" r="4" fill="{color}"/>')
            parts.append(p)
            y += max(28, used + 10)
        y += 8
    return "\n".join(parts), y


def _case_cards(y: int, title: str, subtitle: str, cases: list[tuple]) -> tuple[str, int]:
    """Card per-case: PASS/FAIL esplicito, nessun verdetto sintetico."""
    s, y = _section_header(y, title, subtitle, CYAN)
    parts = [s]
    n = max(1, len(cases))
    gap = 12
    card_w = (W - 2 * MARGIN - gap * (n - 1)) // n
    card_h = 104
    for i, (case_id, passed, note) in enumerate(cases):
        x = MARGIN + i * (card_w + gap)
        color = GREEN if passed else RED
        fill = "#f0fdf4" if passed else "#fef2f2"
        parts.append(_panel(x, y, card_w, card_h, fill=fill, stroke=color,
                            radius=12))
        parts.append(_t(x + 14, y + 24, case_id, size=13, fill=INK,
                        weight=800))
        parts.append(_t(x + 14, y + 46, "PASS" if passed else "FAIL",
                        size=12, fill=color, weight=800))
        p, _ = _paragraph(x + 14, y + 66, note,
                          width_chars=max(18, card_w // 7), size=10,
                          leading=12, max_lines=3, fill=SLATE)
        parts.append(p)
    return "\n".join(parts), y + card_h + 16


def build_svg() -> str:
    """Scarta la vecchia celebration chart; mostra verdetto + evidenza onesta."""
    cycle = latest_cycle()
    mechanisms = mechanism_count()
    skills = skill_count()
    tools = tool_count()
    missing_docstrings = missing_docstring_count()
    parts: list[str] = []
    # Hero
    parts.append(_panel(MARGIN, 24, W - 2 * MARGIN, 158, fill="#0f172a",
                        stroke="#1e293b", radius=22, shadow=True))
    parts.append(_t(MARGIN + 28, 60, "byte-swarmy · Miglioramenti", size=28,
                    fill="#ffffff", weight=800))
    parts.append(_t(MARGIN + 28, 88,
                    "EVIDENCE UPDATE · 2026-12-25 · D2/D4/C5 verdi · Full 1749 · S6 9/10",
                    size=13, fill="#cbd5e1", weight=600))
    parts.append(_pill(W - 300, 46, 238, 32, "D2/D4 GREEN · C5 +30pp", RED,
                       fill="#1f2937"))
    parts.append(_pill(W - 300, 88, 238, 30, "D2 10/11x3 · Full 1749 · S6 9/10", ORANGE,
                       fill="#1f2937"))
    p, _ = _paragraph(MARGIN + 28, 120,
                      "Evidenza corrente (scope dichiarato, no promotion): D4 verde 3/3 consecutive "
                      "10/11, GUI 3/3x3 (203337Z_6a7eba9). C5 ON 9/10 vs OFF 6/10 "
                      "(+30pp). Full 1749 passed (2026-12-25). S6 sysadmin 9/10; D2-sys 10/10 x3.",
                      width_chars=105, size=13, leading=18, max_lines=2,
                      fill="#e2e8f0")
    parts.append(p)
    y = 208
    metric_w = (W - 2 * MARGIN - 36) // 4
    metric_h = 112
    metrics_1 = [
        ("3/3", "D2/D4 consecutive", "10/11 x3 · GUI 3/3x3 · 203337Z_6a7eba9", GREEN),
        ("9/10", "Sysadmin S6", "post-B; D2-sys 10/10 x3 marker-based", ORANGE),
        ("9/10", "C5 planner ON", "OFF 6/10 (+30pp) · repeat +10pp", GREEN),
        ("1749", "Full suite passed", "3 skipped · 1 xfailed · 1080 subtests · 2026-12-25", GREEN),
    ]
    for i, metric in enumerate(metrics_1):
        parts.append(_metric(MARGIN + i * (metric_w + 12), y, metric_w, metric_h, *metric))
    y += metric_h + 14
    metrics_2 = [
        (str(mechanisms), "meccanismi documentati", "non tutti verificati runtime · source docs", PURPLE),
        (str(skills), "skill operative", "BP_* checklist incluse · no runtime extra", CYAN),
        (str(tools), "tool selezionabili", "Chat tools · runtime support non inferito", BLUE),
        (str(missing_docstrings), "docstring mancanti", "moduli CORE/GUI/tools · misurato ora", GREEN),
    ]
    for i, metric in enumerate(metrics_2):
        parts.append(_metric(MARGIN + i * (metric_w + 12), y, metric_w, metric_h, *metric))
    y += metric_h + 30
    s, y = _section_header(
        y, "Verdetto brutale", "Cosa è provato, cosa resta fuorviante, cosa non si può chiamare done.", RED)
    parts.append(s)
    verdicts = [
        ("D2/D4 verde (evidenza)",
         f"{D2_CURRENT}/{D2_REQUIRED_RUNS} run consecutive: 10/11,10/11,10/11 GUI 3/3x3 "
         f"(serie 203337Z_6a7eba9). Gate termico/aborted ok. Nessuna violazione.", GREEN),
        ("C5/S6 (evidenza)",
         "C5: ON 9/10 vs OFF 6/10 (+30pp), repeat +10pp, 0 regressioni. "
         "S6 sysadmin: 9/10 (post-B); D2-sys 10/10 x3 marker-based; residuo sys-fix-02.", ORANGE),
        ("Full suite green",
         f"Full: {FULL_BASELINE['passed']} passed, {FULL_BASELINE['skipped']} skipped, "
         f"{FULL_BASELINE['xfailed']} xfailed, {FULL_BASELINE['subtests']} subtests "
         f"({FULL_BASELINE['commit']}).", GREEN),
    ]
    vw = (W - 2 * MARGIN - 24) // 3
    for i, (title, body, color) in enumerate(verdicts):
        x = MARGIN + i * (vw + 12)
        vy = y
        parts.append(_panel(x, vy, vw, 132,
                            fill=("#fff7f7" if i == 0 else
                                  "#f0fdf4" if i == 2 else "#fffaf0"),
                            stroke=color, radius=12))
        parts.append(_t(x + 14, vy + 25, title, size=15, fill=color, weight=800))
        p, _ = _paragraph(x + 14, vy + 48, body, width_chars=max(24, vw // 8),
                          size=12, leading=16, max_lines=4, fill=SLATE)
        parts.append(p)
    y += 156
    s, y = _section_header(
        y, "Evidenza misurata vs promesse", "Ogni numero dice scope; storico non viene promosso a current.", GREEN)
    parts.append(s)
    full_total = (FULL_BASELINE["passed"] + FULL_BASELINE["failed"] +
                  FULL_BASELINE["errors"] + FULL_BASELINE["skipped"] +
                  FULL_BASELINE["xfailed"])
    for label, value, maximum, color, note in [
        ("D2/D4 consecutive (current)", D2_CURRENT, D2_REQUIRED_RUNS, GREEN,
         f"{D2_CURRENT}/{D2_REQUIRED_RUNS} run consecutive · 10/11 x3 · GUI 3/3 x3 · 203337Z_6a7eba9"),
        ("D2 best case count (current)", D2_HISTORICAL_BEST, D2_TOTAL_CASES, GREEN,
         "10/11 nella serie D4 verde (stesso profilo/gate)."),
        ("S0 single live run (storico)", S0_RUN["passed"], S0_RUN["total"], BLUE,
         f"7/11 · GUI {S0_RUN['gui_passed']}/{S0_RUN['gui_total']} · storico 2026-12-10, non D2"),
        ("S1 subset live (storico)", S1_SUBSET["passed"], S1_SUBSET["total"], CYAN,
         "2/4 · eval-gui-02 + eval-api-01 PASS · storico, non D2"),
        ("GUI S1 subset (storico)", S1_SUBSET["gui_passed"], S1_SUBSET["gui_total"], PURPLE,
         "1/2 · storico; D2 GUI poi verde 3/3 x3"),
        ("Sysadmin live (S6)", 9, 10, ORANGE,
         "9/10 post-B · residuo sys-fix-02 (limite JSON 3B)"),
        ("Sysadmin D2-sys (3 run)", 10, 10, GREEN,
         "10/10 x3 (2026-12-22) marker-based · verify sys-safe-01 FAIL (stub)"),
        ("C5 planner ON (harness)", 9, 10, GREEN,
         "ON 9/10 vs OFF 6/10 (+30pp), repeat +10pp, 0 regressioni"),
        ("Full suite passed (2026-12-25)", FULL_BASELINE["passed"], full_total, GREEN,
         f"{FULL_BASELINE['passed']} passed · {FULL_BASELINE['skipped']} skipped · "
         f"{FULL_BASELINE['xfailed']} xfailed · {FULL_BASELINE['subtests']} subtests · {FULL_BASELINE['commit']}"),
    ]:
        s, y = _hbar(y, label, value, maximum, color, note)
        parts.append(s)
    y += 8
    s, y = _case_cards(
        y, "S1 subset — evidenza live (storico, non D2)",
        "4 casi modificati, workspace isolato per case; stesso modello/profilo; "
        "nessuna soglia o marker toccato. (storico pre-D4 verde)",
        S1_SUBSET["cases"])
    parts.append(s)
    s, y = _list_section(
        y, "S0 pass — 7/11 live (storico)",
        "Casi verdi nella run S0; storico (pre-D4 verde), non D2.",
        S0_PASSED_CASES, CYAN, two_columns=True)
    parts.append(s)
    s, y = _list_section(
        y, "Residuo — limiti dichiarati",
        "D2/D4/C5 verdi su evidenza citata; restano residui reali (no claim extra).",
        KNOWN_FAILURES, ORANGE, two_columns=True)
    parts.append(s)
    s, y = _list_section(
        y, "Fixed in S1 — storico",
        "Verificato con test mirati/full suite S1 (storico). Baseline corrente: 1749 passed, 3 skipped, 1 xfailed.",
        FIXED_S1, GREEN, two_columns=True)
    parts.append(s)
    s, y = _list_section(
        y, "Cosa è davvero migliorato",
        "Implementato e verificato con evidenza citata (scope esplicito).",
        PROVEN, GREEN)
    parts.append(s)

    s, y = _render_spider(
        y, "Radar capacità — nucleo (indicativo)",
        "Punteggi 0–4 prudenti con evidenza per casistica (sotto); assi senza run dedicate restano indicativi. "
        "Evidenza forte: D2/D4 verde, C5 +30pp, Full 1749; sys-fix-02 residuo.",
        CORE_RADAR_AXES, current=CORE_RADAR_CURRENT, goal=CORE_RADAR_GOAL,
        senior=CORE_RADAR_SENIOR, radius=145)
    parts.append(s)
    s, y = _list_section(
        y, "Evidenze radar per casistica",
        "Ogni valore deriva dall'evidenza citata; dove manca runtime verificato il valore resta prudente (1/4).",
        RADAR_EVIDENCE, CYAN)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar verticale sysadmin (L0/L1/L2)",
        "Evidenza: D2-sys 3 run 10/10 (2026-12-22), suite-safe 10/10 x3, marker-based; "
        "verify sys-safe-01 FAIL (main.py stub). Preflight/audit/escalation non implementati.",
        SYSADMIN_RADAR_AXES, current=SYSADMIN_RADAR_CURRENT,
        goal=SYSADMIN_RADAR_GOAL, senior=SYSADMIN_RADAR_SENIOR, radius=145)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar CMS completo",
        "Tutti i CMS/framework verificati nel backlog; `BP_CMS` + `BP_PHP` checklist, "
        "no runtime; skill specifiche `BP_WORDPRESS`, `BP_DRUPAL`, `BP_JOOMLA`, "
        "`BP_LARAVEL`, `BP_SYMFONY`, `BP_CMS_ADMIN` proposed non create.",
        CMS_NAMES, radius=155)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar JavaScript web completo",
        "JS/TS + framework web verificati; `BP_JS_WEB` checklist, no scaffold runtime; "
        "scelta UN framework per task; no mixing; valori 1/4 = checklist, nessuna eval runtime.",
        JS_FRAMEWORKS, radius=155)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar JavaScript desktop",
        "Electron + Tauri + NW.js; `BP_JS_DESKTOP` checklist; `BP_ELECTRON`, "
        "`BP_TAURI`, `BP_DESKTOP` proposed; no packaging/runtime verified (1/4 backlog).",
        JS_DESKTOP, radius=140)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar Django completo",
        "`BP_DJANGO` checklist + backlog; no runtime Django; `BP_DRF`, "
        "`BP_DJANGO_ADMIN`, `BP_DJANGO_TEMPLATES`, `BP_DJANGO_FORMS`, `BP_DJANGO_API` proposed; "
        "nessuna eval runtime (1/4 checklist).",
        DJANGO_COMPONENTS, radius=155)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar mobile / cross-platform completo",
        "`BP_ANDROID_IOS` base; `mobile-scaffold` SwiftUI + Kotlin Compose (2/4 scaffold); "
        "no SDK build verified; React Native/Flutter/Capacitor/Ionic/Tauri/PWA backlog (1/4).",
        MOBILE_PLATFORMS,
        current=[2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1],
        goal=[3] * len(MOBILE_PLATFORMS), radius=155)
    parts.append(s)
    s, y = _render_spider(
        y, "Radar linguaggi / piattaforme",
        "Python 4 (suite 1749 + Qt6 + SQLite); SQL 2 (DB preferenze, 44 test); "
        "Kotlin/Swift 2 scaffold; JS/TS/PHP/Dart/HTML/CSS 1 checklist-only, no runtime claim.",
        LANGUAGES,
        current=[4, 1, 1, 1, 2, 2, 2, 1, 1, 1],
        goal=[4, 3, 3, 3, 3, 3, 3, 3, 3, 3], radius=150)
    parts.append(s)

    s, y = _list_section(
        y, "Cosa NON è ancora vero",
        "Brutal honesty: non confondere documentazione, test locali e risultato reale.",
        GAPS, ORANGE, two_columns=True)
    parts.append(s)
    s, y = _list_section(
        y, "Roadmap ordinata",
        "Prossimo: mantenere evidenza D2/D4/C5, chiudere verifica semantica sysadmin, nuove verticali solo con eval; no scope creep.",
        ROADMAP, BLUE)
    parts.append(s)
    total_h = y + 44
    footer_y = y + 18
    parts.append(f'<line x1="{MARGIN}" y1="{footer_y - 10}" x2="{W - MARGIN}" y2="{footer_y - 10}" stroke="{BORDER}"/>')
    parts.append(_t(MARGIN, footer_y + 8,
                    f"Verificato {CURRENT_VERIFIED_DATE} · base HEAD {CURRENT_HEAD} · "
                    f"S0 7/11 · S1 2/4 · full 1749/3skip/1xfail (2026-12-25) · "
                    f"Cycle {cycle} historical · deterministico zero LLM",
                    size=11, fill=MUTED))
    parts.append(_t(W - MARGIN, footer_y + 8, "No test ⇒ no claim · no screenshot ⇒ no pixel claim",
                    size=11, fill=MUTED, anchor="end"))
    background = f'<rect width="{W}" height="{total_h}" fill="{PAPER}"/>'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" '
        f'height="{total_h}" viewBox="0 0 {W} {total_h}" '
        f'role="img" aria-labelledby="title desc">\n'
        f'<title id="title">byte-swarmy Miglioramenti — reality check</title>\n'
        f'<desc id="desc">Scheda aggiornata con evidenza: D2/D4 verdi, C5 no-regressioni, '
        f'Full suite 1749 passed / 3 skipped / 1 xfailed (2026-12-25), sysadmin 9/10 e D2-sys 10/10 x3 marker-based, '
        f'radar con evidenze per casistica, gap e roadmap.</desc>\n'
        f'{background}\n' + "\n".join(parts) + "\n</svg>\n"
    )


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    svg = build_svg()
    import xml.dom.minidom
    xml.dom.minidom.parseString(svg)
    OUT.write_text(svg, encoding="utf-8")
    rel = OUT.relative_to(ROOT) if OUT.is_relative_to(ROOT) else OUT
    print(f"scritto {rel} ({len(svg.encode('utf-8'))} byte, well-formed OK)")


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    main()
