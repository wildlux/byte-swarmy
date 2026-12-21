---
name: project-radiography
description: Radiografia fredda di un progetto (zero LLM) prima di una campagna di refactoring — censimento file per tipo, salute di compilazione, god-file, marker di debito, build system, code_map. Usa quando si aggiunge un nuovo progetto target, si vuole capire "com'è fatto" un codebase, o prima di popolare il debt ledger.
---

# Radiografia progetto (fredda, zero LLM)

Analisi statica deterministica prima di toccare un codebase: alimenta debt ledger (premesse reali) e code_map. Ripetibile; compatibile con limite 60°C.

## 1) Censimento per tipo
```bash
cd <progetto>
find . -type f -not -path "*/.git/*" | sed 's/.*\.//' | sort | uniq -c | sort -rn | head -10
```

## 2) Distribuzione lingua principale
```bash
find . -name "*.py" -not -path "*/.git/*" | sed 's|^\./||; s|/[^/]*$||' | sort | uniq -c | sort -rn | head -12
```

## 3) Salute compilazione (prima verifica, gratis)
```bash
# Python
find . -name "*.py" -not -path "*/.venv/*" -not -path "*/.git/*" -print0 | xargs -0 -I{} python3 -m py_compile {}
# C/C++ (se build esiste): cmake --build build -j1 2>&1 | tail -40
```

## 4) God-file / hotspot
```bash
find . -name "*.py" -not -path "*/.venv/*" -not -path "*/.git/*" -printf '%s %p
' | sort -rn | head -15
```

## 5) Marker debito
```bash
rg -n "TODO|FIXME|HACK|XXX|DEPRECATED" <src> | head -40
```

## 6) Build/test system
- Identifica build (`pyproject`, `cmake`, `Makefile`, `package.json`) e comando test reale.
- Annota comando minimo di verifica per item.

## 7) Output utile al ledger
Per ogni hotspot: file, dimensione/LOC, rischio, verifica deterministica, priorità/effort.
Poi registra con `CORE.debt_ledger` (`add` con rationale misurato) e usa `next`.
