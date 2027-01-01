# -*- coding: utf-8 -*-
"""SEC-03: safe mode deve applicare restrizioni reali."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from SAFETY.security_checks import apply_safe_mode  # noqa: E402


def test_apply_safe_mode_restricts_config():
    cfg = {
        "safety": {"sandbox_enabled": False, "max_attempts": 9},
        "routing": {"timeout_bash": 120, "max_bg_processes": 4},
        "security": {"enabled": True, "max_output_chars": 50000,
                     "max_file_size_write": 200000, "max_memory_mb": 1024},
    }
    out = apply_safe_mode(cfg, logging.getLogger("test-safe-mode"))

    assert out is cfg
    assert cfg["safety"]["sandbox_enabled"] is True
    assert cfg["safety"]["safe_mode"] is True
    assert cfg["routing"]["timeout_bash"] <= 15
    assert cfg["routing"]["max_bg_processes"] == 0
    assert cfg["security"]["max_output_chars"] <= 4000
    assert cfg["security"]["max_file_size_write"] <= 65536
    assert cfg["security"]["max_memory_mb"] <= 256
