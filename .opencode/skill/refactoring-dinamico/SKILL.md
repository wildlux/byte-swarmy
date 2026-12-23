---
name: refactoring-dinamico
description: Skill per refactoring dinamico (extract/move/split) guidato da mappa: individua file/simbolo sorgente, definisce target, applica patch minima e verifica. Usa quando il refactor non è un rename meccanico ma richiede estrarre logica, spostare funzioni, o riorganizzare codice mantenendo comportamento.
---

# Refactoring dinamico — mappa → patch minima → verifica

Usa questa skill quando il task chiede "estrai", "sposta", "separa", "modularizza"
logica esistente (non semplice rename). Regola: **prima mappa, poi tocca**.

## 1. Mappa (obbligatoria, prima di scrivere)
- Leggi il task e identifica: **simbolo target** richiesto, **file target** (se indicato), **comportamento da preservare**.
- Trova la sorgente reale: `rg`/`read_file`/`find_references` per localizzare la logica da estrarre (funzione lunga, blocco validazione, ecc.).
- Se esiste già un simbolo/file con nome target, leggilo: decidi se aggiornare quello o il file richiesto dal task (mai lasciare stub fuorviante).
- Output mentale/nota: `source_file`, `target_file`, `symbol`, `call_sites`, `rischi`.

## 2. Piano minimo
- Una sola leva: estrai/sposta solo la logica richiesta.
- Mantieni API/comportamento esistenti; passa parametri espliciti (niente globali impliciti).
- Se il task nomina il file target, scrivi lì; altrimenti usa il file dove vive la logica e aggiorna gli import/call-site necessari.

## 3. Apply
- Preferisci `edit_file`/patch mirata; usa `write_file` solo se serve file nuovo o riscrittura completa piccola.
- Dopo l'estrazione, **usa** la nuova funzione nel punto originale (sostituisci il blocco inline con la chiamata).
- Non lasciare duplicati/stub: il simbolo target deve avere implementazione reale.

## 4. Verifica (deterministica)
- `python3 -m py_compile <file>`
- `python3 -m pyflakes <file>` (se disponibile)
- `semantic_check.py` / test mirati / esecuzione minima del contratto richiesto.
- Se il task richiede marker/nome funzione, verifica che esista nel **file target corretto**.

## 5. Cosa non fare
- Non fare rename globale cieco (usa `refactoring-mecc` per rename).
- Non creare una funzione nel file sbagliato solo per soddisfare il nome.
- Non cambiare comportamento non richiesto.
- Non dichiarare "fatto" se il blocco estratto non è collegato ai call-site.
