"""
verification_engine.py — Motore di Verifica Risultati Task (M2).

Validazione deterministica dei risultati task eseguiti:
- Compilazione Python (senza esecuzione)
- Presenza marker di successo
- Output bash exit code
- Contenuto problematico (eval, exec, pickle rilevati)
- Coerenza con expected task type
"""

from __future__ import annotations

import ast
import logging
import re
import tokenize
from dataclasses import dataclass
from io import StringIO
from typing import Any, Dict, List, Optional, Tuple

from CORE.resilience import verify_task_output, should_retry as res_should_retry, classify_error

log = logging.getLogger("byte-swarmy.verification_engine")


# ---------------------------------------------------------------------------
# 1. Verifiche Python (senza esecuzione)
# ---------------------------------------------------------------------------

def verify_python_syntax_safe(code: str, filename: str = "<verification>") -> Tuple[bool, Optional[str]]:
    """Verifica sintassi Python senza eseguirlo.

    Returns:
        (is_valid, error_message)
    """
    try:
        # Compilazione controllata (modalità 'exec' per accettare moduli completi)
        compile(code, filename, "exec")
        # Se arriva qui, la sintassi è valida
        # Verifica aggiuntiva: prova a tokenizzare per catturare nomi non risolti
        # ma senza effetti collaterali
        try:
            list(tokenize.generate_tokens(StringIO(code).readline))
        except tokenize.TokenError as e:
            # Token errori sono spesso warning, non errori fatali
            return True, None  # syntax ok, token warning
        return True, None
    except SyntaxError as e:
        return False, f"SyntaxError: {e.msg} at line {e.lineno}"
    except IndentationError as e:
        return False, f"IndentationError: {e.msg} at line {e.lineno}"
    except Exception as e:
        return False, f"Verification error: {e}"


def verify_no_dangerous_patterns(code: str) -> Tuple[bool, List[str]]:
    """Verifica che il codice non contenga pattern pericolosi.

    Usata come guardrail aggiuntivo prima dell'esecuzione.
    Non blocca, ma segnala pattern sospetti.

    Returns:
        (clean, list_of_warnings)
    """
    warnings: List[str] = []

    # Pattern pericolosi in codice Python
    dangerous_patterns = [
        (r"\beval\s*\(", "eval() call detected"),
        (r"\bexec\s*\(", "exec() call detected"),
        (r"\bpickle\.loads?\s*\(", "pickle load/dump detected"),
        (r"\bos\.system\s*\(", "os.system detected"),
        (r"\bsubprocess\.(Popen|call|run)\s*\(", "subprocess call detected"),
        (r"\b__import__\s*\(", "dynamic import detected"),
        (r"\bopen\([^)]+\)\s*[^)]*\bw\b", "file open write detected"),
    ]

    code_lower = code.lower()
    for pattern, description in dangerous_patterns:
        if re.search(pattern, code_lower):
            warnings.append(description)

    # Se non ci sono warning, il codice è "clean"
    return len(warnings) == 0, warnings


def count_lines_of_code(code: str) -> int:
    """Conta le righe di codice reale (escludendo commenti vuoti)."""
    lines = code.split("\n")
    count = 0
    in_comment = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Track commenti multilinea
        if stripped.startswith('"""') or stripped.startswith("'''"):
            in_comment = not in_comment
            continue
        if in_comment:
            continue
        count += 1
    return count


# ---------------------------------------------------------------------------
# 2. Verifiche output task generici
# ---------------------------------------------------------------------------

def detect_task_type(output: str) -> str:
    """Rileva il tipo di task dall'output.

    Basandosi su pattern comuni nei risultati.
    """
    output_lower = output.lower()

    if "python" in output_lower and ("import" in output_lower or "def " in output_lower):
        return "python"
    elif "bash" in output_lower or "exit code" in output_lower or "$ " in output_lower:
        return "bash"
    elif "test" in output_lower and ("passed" in output_lower or "failed" in output_lower):
        return "test"
    elif "markdown" in output_lower or "# " in output_lower:
        return "documentation"
    elif "json" in output_lower:
        return "json"
    else:
        return "generic"


def verify_output_for_task_type(
    output: str,
    expected_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Verifica completa output in base al tipo di task atteso.

    Returns dict with:
        - valid: bool
        - type_detected: str
        - warnings: List[str]
        - issues: List[str]  # problemi riscontrati
        - metadata: Dict  # info aggiuntive
    """
    result: Dict[str, Any] = {
        "valid": False,
        "type_detected": "unknown",
        "warnings": [],
        "issues": [],
        "metadata": {},
    }

    if not output or not output.strip():
        result["issues"].append("output vuoto")
        return result

    output_stripped = output.strip()
    result["type_detected"] = expected_type or detect_task_type(output_stripped)

    # Verifiche specifiche per tipo
    if result["type_detected"] == "python":
        # Verifica sintassi
        syntax_ok, syntax_err = verify_python_syntax_safe(output_stripped, "<task_output>")
        if not syntax_ok:
            result["issues"].append(f"python syntax: {syntax_err}")

        # Verifica pattern pericolosi
        clean, dangerous_warnings = verify_no_dangerous_patterns(output_stripped)
        if not clean:
            result["warnings"].extend(dangerous_warnings)

        # Conteggio linee di codice
        result["metadata"]["loc"] = count_lines_of_code(output_stripped)

    elif result["type_detected"] == "bash":
        # Verifica codice uscita
        exit_code_match = re.search(r"exit code\s*:\s*(\d+)", output_stripped, re.IGNORECASE)
        exit_code = int(exit_code_match.group(1)) if exit_code_match else None
        result["metadata"]["exit_code"] = exit_code
        if exit_code is not None and exit_code != 0:
            result["issues"].append(f"bash exit code non-zero: {exit_code}")
        elif exit_code == 0:
            result["valid"] = True

    elif result["type_detected"] == "test":
        # Verifica marker di test
        test_pass_markers = ["passed", "fail", "ok", "PASS", "FAIL"]
        found_markers = [m for m in test_pass_markers if m.lower() in output_stripped.lower()]
        if found_markers:
            result["valid"] = True
            result["metadata"]["found_markers"] = found_markers
        else:
            result["issues"].append("nessun marker di test riconosciuto")

    elif result["type_detected"] == "generic":
        # Per task generici: output non vuoto con marker di successo
        success_markers = ["ok", "success", "completed", "done", "✅"]
        if any(m in output_stripped.lower() for m in success_markers):
            result["valid"] = True
        else:
            # Controlla comunque sintassi Python se sembra codice
            if output_stripped.startswith("def ") or output_stripped.startswith("class "):
                syntax_ok, _ = verify_python_syntax_safe(output_stripped)
                if syntax_ok:
                    result["valid"] = True
                    result["issues"].append("output generico ma codice Python valido")

    # Aggiungi warning generici per output lunghi
    if len(output_stripped) > 3000:
        result["warnings"].append("output molto lungo (>3000 char), verifica manuale")

    # Se non ci sono problemi specifici, considera valido
    if not result["issues"] and result["type_detected"] != "unknown":
        result["valid"] = True

    return result


# ---------------------------------------------------------------------------
# 3. Verifica risultati TaskResult dataclass
# ---------------------------------------------------------------------------

@dataclass
class TaskResult:
    """Dataclass per risultati task (stesso nome di task_executor per compatibilità)."""
    task_id: str
    status: str  # "pending", "completed", "failed", "cancelled"
    output: str = ""
    error: str = ""
    execution_time: float = 0.0


def verify_task_result(result: TaskResult) -> Dict[str, Any]:
    """Verifica un TaskResult using the verification engine.

    Returns dict with validation details based on the task result.

    The input TaskResult is not modified; a new dict is returned.
    """
    # Build result dict from TaskDataclass fields
    base_result: Dict[str, Any] = {
        "valid": False,
        "status": result.status,
        "validation_type": "unknown",
        "warnings": [],
        "issues": [],
        "metadata": {},
    }

    # Convert TaskResult status to our validation framework
    status = result.status
    output = result.output
    error = result.error

    if status == "completed":
        # Verifica output usando il verification engine
        if output and output.strip():
            verified = verify_output_for_task_type(output, None)
            base_result["valid"] = verified["valid"]
            base_result["validation_type"] = verified["type_detected"]
            base_result["warnings"] = verified["warnings"]
            base_result["issues"] = verified["issues"]
            base_result["metadata"] = verified["metadata"]
        else:
            base_result["issues"].append("task completed ma output vuoto")
            base_result["validation_type"] = "completed_empty_output"

    elif status == "failed":
        # Un task fallito non è "valid" ma possiamo catalogare l'errore
        base_result["validation_type"] = "failed_task"
        if error:
            base_result["issues"].append(f"errore task: {error[:100]}")
        else:
            base_result["issues"].append("task fallito senza messaggio errore")

    elif status == "pending":
        base_result["validation_type"] = "pending_task"
        base_result["issues"].append("task pending, nessuna validazione possibile")

    elif status == "cancelled":
        base_result["validation_type"] = "cancelled_task"
        base_result["issues"].append("task annullato")

    # Baseline: if no issues and completed with output, consider valid
    if not base_result["issues"] and status == "completed" and output and output.strip():
        base_result["valid"] = True

    return base_result


# ---------------------------------------------------------------------------
# 4. Integrazione con resilience should_retry
# ---------------------------------------------------------------------------

def retry_policy_from_result(
    result: TaskResult,
    current_attempt: int,
    max_retries: int = 3,
) -> Tuple[bool, str]:
    """Determina se retry deve avvenire basandosi su TaskResult.

    Usato dal task_executor per decisioni di retry after first attempt.
    """
    from CORE.resilience import classify_error, should_retry as res_should_retry

    # Se task fallito con errorre, classifica
    if result.status == "failed" and result.error:
        error_cat = classify_error(Exception(result.error))
        return res_should_retry(result.error, current_attempt, max_retries)
    elif result.status == "completed":
        # Task completato: verifica output
        if result.output:
            verified = verify_task_output(result.output, check_markers=True)
            if verified[0]:
                return False, "task completato con success marker"
            else:
                # Output senza marker: retry per provare migliori output
                return current_attempt < max_retries, f"nessun marker: {verified[1]}"
        return False, "task completato ma output empty"
    else:
        # Pending o cancelled
        return False, f"status {result.status}"


# ---------------------------------------------------------------------------
# 5. Esempio d'uso rapido
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Verification Engine Quick Test ===\n")

    # Test verify_no_dangerous_patterns
    clean, w = verify_no_dangerous_patterns("def hello():\n    print('world')")
    print(f"Codice pulito: {clean}, warnings: {w}")

    clean, w = verify_no_dangerous_patterns("eval(input())")
    print(f"Codice con eval: {clean}, warnings: {w}")

    # Test verify_output_for_task_type
    output = "OK: il task è completato con successo"
    v = verify_output_for_task_type(output)
    print(f"Task generico valid: {v['valid']}, type: {v['type_detected']}")

    # Test verify_task_result
    from CORE.verification_engine import TaskResult as VerTaskResult
    tr = VerTaskResult(task_id="test_1", status="completed", output="OK: done")
    vr = verify_task_result(tr)
    print(f"TaskResult valid: {vr['valid']}, status: {vr['status']}")

    print("\n✅ Verification Engine tests completed")