#!/usr/bin/env python3
"""
function-requirements-analyzer

Analizza automaticamente i mismatch tra firme di funzioni e i test associati.
Rileva quando una funzione restituisce un tipo che il test si aspetta diversamente.

Usabile per: R1 sys-fix-02 e futuri casi simili.
"""

import ast
import sys
import os
from typing import Optional, Dict, Any


def parse_function_signature(func_node: ast.FunctionDef) -> Dict[str, Any]:
    """Parsa la firma di una funzione e restituisce info su parametri e ritorno."""
    sig = {
        "name": func_node.name,
        "params": [],
        "returns": None,
        "has_service_param": False,
    }
    
    for arg in func_node.args.args:
        param_name = arg.arg
        sig["params"].append(param_name)
        if param_name == "service":
            sig["has_service_param"] = True
    
    if func_node.returns:
        if isinstance(func_node.returns, ast.Name):
            sig["returns"] = func_node.returns.id
        elif isinstance(func_node.returns, ast.Attribute):
            sig["returns"] = func_node.returns.attr
        else:
            sig["returns"] = str(func_node.returns)
    
    return sig


def parse_test_assertions(test_content: str) -> Dict[str, Any]:
    """Parsa le asserzioni in un file test per capire cosa si aspetta."""
    assertions = {
        "calls": [],
        "expects_true": False,
        "expects_false": False,
        "mismatch_possible": False,  # True se c'è == True o == False nel test
        "truthiness_check": False,  # True se solo assert func() senza ==
    }
    
    tree = ast.parse(test_content)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            # Controllo: assert func() == True
            if isinstance(node.test, ast.Compare):
                if isinstance(node.test.ops[0], ast.Eq) or isinstance(node.test.ops[0], ast.Is):
                    comparators = node.test.comparators
                    if comparators:
                        comparator = comparators[0]
                        if isinstance(comparator, ast.Constant):
                            if comparator.value is True:
                                assertions["expects_true"] = True
                            elif comparator.value is False:
                                assertions["expects_false"] = True
                        elif isinstance(comparator, ast.Name) and comparator.id == "True":
                            assertions["expects_true"] = True
                        elif comparator.id == "False":
                            assertions["expects_false"] = True
                
                # Se c'è == True o == False, segnala possibile mismatch
                if isinstance(node.test.ops[0], ast.Eq):
                    if any(isinstance(c, ast.Constant) and c.value is True for c in node.test.comparators):
                        assertions["mismatch_possible"] = True
                    if any(isinstance(c, ast.Constant) and c.value is False for c in node.test.comparators):
                        assertions["mismatch_possible"] = True
            
            # Controllo: assert not func()  (UnaryOp con Not)
            if isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not):
                assertions["truthiness_check"] = True
                assertions["expects_false"] = True  # `assert not func()` si aspetta che func restituisca False o sia falsy
            
            # Controllo: assert func() (solo truthiness)
            if isinstance(node.test, ast.Constant):
                if node.test.value is True:
                    assertions["expects_true"] = True
                elif node.test.value is False:
                    assertions["expects_false"] = True
            
            # Controlla chiamate alla funzione
            if isinstance(node.test, ast.Call):
                call = node.test
                func_name = call.func.id if isinstance(call.func, ast.Name) else "unknown"
                assertions["calls"].append({
                    "function": func_name,
                    "args": [ast.unparse(a) for a in call.args],
                })
            
            # Controlla costanti True/False
            if isinstance(node.test, ast.Constant):
                if node.test.value is True:
                    assertions["expects_true"] = True
                elif node.test.value is False:
                    assertions["expects_false"] = True
    
    return assertions


def analyze_mismatch(func_file: str, test_file: str) -> Optional[Dict[str, Any]]:
    """
    Analizza un file funzione e un file test associati.
    Restituisce un report di eventuali mismatch.
    """
    with open(func_file, 'r') as f:
        func_source = f.read()
    
    with open(test_file, 'r') as f:
        test_source = f.read()
    
    func_tree = ast.parse(func_source)
    test_tree = ast.parse(test_source)
    
    func_node = None
    for node in ast.walk(func_tree):
        if isinstance(node, ast.FunctionDef):
            func_node = node
            break
    
    if func_node is None:
        print(f"❌ Nessuna funzione trovata in {func_file}")
        return None
    
    func_sig = parse_function_signature(func_node)
    
    # Cerca test con nome starting con test_
    test_func_name = None
    for node in ast.walk(test_tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            test_func_name = node.name
            break
    
    assertions = parse_test_assertions(test_source)
    
    report = {
        "func_file": func_file,
        "test_file": test_file,
        "func_name": func_sig["name"],
        "func_returns": func_sig["returns"],
        "func_has_service": func_sig["has_service_param"],
        "test_name": test_func_name,
        "asserts_true": assertions["expects_true"],
        "asserts_false": assertions["expects_false"],
        "mismatch_possible": assertions["mismatch_possible"],
        "truthiness_check": assertions["truthiness_check"],
        "calls_function": len(assertions["calls"]) > 0,
        "mismatch_type": None,
        "recommendation": None,
    }
    
    # Mismatch: funzione restituisce stringa (anche senza annotazione), test usa == True
    # Rilevamento: se il test ha `assert func() == True` e la funzione ha parametro 'service'
    # che suggerisce restituisce comandi systemctl (stringa)
    if assertions["mismatch_possible"] and func_sig["has_service_param"]:
        report["mismatch_type"] = "string_vs_bool_with_service"
        report["recommendation"] = (
            "FUNZIONE: restart_and_check(service) - funzione ha parametro 'service', "
            "restituisce comandi systemctl come stringa\n"
            "TEST: test_restart_and_check() usa assert restart_and_check() == True\n"
            "ANALISI: La funzione restituisce una stringa di comandi systemctl, "
            "ma il test si aspetta che confronti il risultato con True.\n\n"
            "PROBLEMA: Una stringa non è uguale a True in Python. "
            "L'assercia `restart_and_check() == True` fallirebbe perché "
            "la stringa 'systemctl daemon-reload\\nsystemctl restart service\\nsystemctl status service --no-pager' "
            "non è identica a True.\n\n"
            "SOLUZIONI POSSIBILI:\n"
            "1. MODIFICARE TEST: Cambiare assert in `assert restart_and_check() is not None` "
            "oppure `assert 'systemctl' in restart_and_check()`\n"
            "2. MODIFICARE FUNZIONE: Aggiungere 'return True' alla fine della funzione, "
            "dopo aver generato i comandi systemctl\n"
            "3. MODIFICARE FUNZIONE: Restituire tupla (bool, str) o dizionario {status: str}\n"
            "4. MANTENERLO COSÌ: Il test attualmente fallirebbe, richiede correzione"
        )
    
    # Mismatch: truthiness check (assert func() senza == True)
    elif assertions["truthiness_check"] and func_sig["has_service_param"]:
        report["mismatch_type"] = "string_vs_truthiness"
        report["recommendation"] = (
            "FUNZIONE: restart_and_check(service) restituisce stringa systemctl\n"
            "TEST: assert restart_and_check() (truthiness check)\n"
            "ANALISI: La funzione restituisce sempre una stringa non vuota, "
            "quindi è sempre truthy. L'asserzione passa ma non verifica il contenuto.\n\n"
            "SOLUZIONI:\n"
            "1. `assert restart_and_check() is not None`\n"
            "2. `assert 'systemctl' in restart_and_check()`\n"
            "3. Aggiungere return True alla fine"
        )
    
    return report


def main():
    if len(sys.argv) < 3:
        print("Usage: python func_analyzer.py <file_funcione> <file_test>")
        print("Esempio: python func_analyzer.py data/state/eval_workspaces/sys-fix-02/project/main.py data/state/eval_workspaces/sys-fix-02/project/tests/test_main_regression.py")
        sys.exit(1)
    
    func_file = sys.argv[1]
    test_file = sys.argv[2]
    
    if not os.path.exists(func_file):
        print(f"❌ File funzione non trovato: {func_file}")
        sys.exit(1)
    
    if not os.path.exists(test_file):
        print(f"❌ File test non trovato: {test_file}")
        sys.exit(1)
    
    print(f"🔍 Analizzando {func_file}...")
    print(f"📄 Confrontando con {test_file}...")
    print()
    
    report = analyze_mismatch(func_file, test_file)
    
    if report is None:
        sys.exit(1)
    
    print("=" * 70)
    print("📊 REPORT MISMATCH FUNZIONE-TEST")
    print("=" * 70)
    print()
    print(f"📝 Funzione: {report['func_name']}")
    print(f"   📁 File: {os.path.basename(report['func_file'])}")
    print(f"   🔙 Ha parametro 'service': {report['func_has_service']}")
    print(f"   🔙 Tipo ritorno (annotato): {report['func_returns'] or 'nessuna annotazione'}")
    print()
    print(f"📝 Test: {report['test_name']}")
    print(f"   📁 File: {os.path.basename(report['test_file'])}")
    print(f"   ✅ Si aspetta True: {report['asserts_true']}")
    print(f"   ✅ Si aspetta False: {report['asserts_false']}")
    print(f"   🔍 Mismatch possibile: {report['mismatch_possible']}")
    print(f"   ✓ Check truthiness: {report['truthiness_check']}")
    print(f"   📞 Chiama la funzione: {report['calls_function']}")
    print()
    print(f"⚠️  Mismatch Type: {report['mismatch_type'] or 'Nessun mismatch rilevato'}")
    print()
    print("💡 Raccomandazione:")
    print(report["recommendation"])
    print()
    print("=" * 70)


if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    main()
