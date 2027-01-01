"""
security_checks.py — System-level Isolation Validator
Verifica se il sistema gira in un ambiente isolato e sicuro.
"""

from __future__ import annotations
import os
import pwd
import logging
from typing import Tuple

def check_isolation() -> Tuple[bool, str]:
    """
    Verifica l'isolamento del sistema.
    Ritorna (is_safe, reason).
    """
    # 1. Verifica Utente Dedicato
    # L'utente non deve essere root e non deve essere l'utente primario del sistema (se possibile)
    try:
        username = pwd.getpwuid(os.getuid()).pw_name
        if username == "root":
            return False, "Il sistema gira come ROOT. Rischio critico di escalation."

        # In un setup ideale, l'utente si chiama 'byteswarmy'
        # Se non lo è, non è un errore fatale ma un warning
    except Exception as e:
        return False, f"Impossibile verificare l'utente: {e}"

    # 2. Verifica Cgroups (Memory/CPU limits)
    # Controlliamo se esistono i file di limite in /sys/fs/cgroup
    # Nota: questo dipende dalla versione del kernel e se è cgroup v1 o v2
    # (cgroups richiede root per l'installazione: non bloccante, solo
    # informativo — il limite di memoria resta gestito da RLIMIT_AS.)


    # 3. Verifica Bubblewrap installato (già fatto in tools.py, ma qui lo rendiamo sistemico)
    import subprocess
    try:
        subprocess.run(["bwrap", "--version"], capture_output=True, check=True, timeout=5)
    except Exception:
        return False, "Bubblewrap non installato. L'isolamento dei processi è disabilitato."

    return True, "Isolamento verificato."

def apply_safe_mode(config, logger: logging.Logger):
    """Attiva restrizioni reali se l'isolamento è insufficiente (fail-closed)."""
    logger.warning("⚠️  MODALITÀ SAFE MODE ATTIVA: isolamento insufficiente.")
    logger.warning("Applicate restrizioni severe a sandbox/tool/timeout/output.")
    if not isinstance(config, dict):
        return config
    safety = config.setdefault("safety", {})
    routing = config.setdefault("routing", {})
    security = config.setdefault("security", {})

    safety["sandbox_enabled"] = True
    safety["safe_mode"] = True
    try:
        routing["timeout_bash"] = min(int(routing.get("timeout_bash", 15) or 15), 15)
    except Exception:
        routing["timeout_bash"] = 15
    routing["max_bg_processes"] = 0
    try:
        security["max_output_chars"] = min(
            int(security.get("max_output_chars", 4000) or 4000), 4000)
    except Exception:
        security["max_output_chars"] = 4000
    try:
        security["max_file_size_write"] = min(
            int(security.get("max_file_size_write", 65536) or 65536), 65536)
    except Exception:
        security["max_file_size_write"] = 65536
    try:
        security["max_memory_mb"] = min(
            int(security.get("max_memory_mb", 256) or 256), 256)
    except Exception:
        security["max_memory_mb"] = 256

    logger.warning(
        "Safe mode enforced: sandbox=ON bg=0 timeout_bash<=15s "
        "output<=4000B file_write<=65536B mem<=256MB")
    return config
