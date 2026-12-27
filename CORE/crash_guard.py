"""Crash/error guard centralizzato.

Installa sys.excepthook e sys.unraisablehook per registrare errori non
gestiti in logs/crash.log e (opzionalmente) in un log componente.
Usare negli entrypoint GUI/orchestratore/tool.
"""
from __future__ import annotations

import sys
import traceback
from datetime import datetime
from pathlib import Path


def _write_line(path: Path, line: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def _fmt_exc(exc_type, exc_value, exc_tb) -> str:
    try:
        return "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    except Exception:
        return f"{exc_type!r}: {exc_value!r}"


def install(base_dir: str | Path, component: str = "app", extra_log: str | Path | None = None) -> None:
    """Installa hook globali. Idempotente (non sovrappone se già installato)."""
    if getattr(sys, "_byteswarmy_crash_guard_installed", False):
        return
    base = Path(base_dir)
    crash_log = base / "logs" / "crash.log"
    extra = Path(extra_log) if extra_log else None
    old_hook = sys.excepthook
    old_unraisable = getattr(sys, "unraisablehook", None)

    def _emit(prefix: str, text: str) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] [ERROR] [{component}] {prefix}\n{text}\n"
        _write_line(crash_log, line)
        if extra is not None:
            _write_line(extra, line)

    def _hook(exc_type, exc_value, exc_tb):
        try:
            _emit("UNHANDLED_EXCEPTION", _fmt_exc(exc_type, exc_value, exc_tb))
        except Exception:
            pass
        try:
            old_hook(exc_type, exc_value, exc_tb)
        except Exception:
            pass

    def _unraisable_hook(unraisable):
        try:
            tb = _fmt_exc(
                getattr(unraisable, "exc_type", type(getattr(unraisable, "exc_value", Exception))),
                getattr(unraisable, "exc_value", None),
                getattr(unraisable, "exc_traceback", None),
            )
            msg = f"{getattr(unraisable, 'err_msg', 'unraisable')}: {getattr(unraisable, 'object', None)!r}\n{tb}"
            _emit("UNRAISABLE_EXCEPTION", msg)
        except Exception:
            pass
        try:
            if old_unraisable is not None:
                old_unraisable(unraisable)
        except Exception:
            pass

    sys.excepthook = _hook
    if old_unraisable is not None:
        sys.unraisablehook = _unraisable_hook
    sys._byteswarmy_crash_guard_installed = True
