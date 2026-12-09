---
id: BP_SICUREZZA
title: Best practice sicurezza informatica (checklist)
keywords: best practice sicurezza, sicurezza informatica, cybersecurity, appsec, owasp, checklist sicurezza, code review sicurezza, vulnerability assessment, penetration test, threat modeling
---
# Best practice — Sicurezza informatica

Checklist per progettare, sviluppare o revisionare software sicuro.

## Modello di minaccia
- Identifica asset, attori e superfici di attacco prima di scrivere codice.
- Assume che input, rete e dipendenze siano ostili (zero trust).
- Applica il principio del minimo privilegio a utenti, servizi e processi.

## Input e output
- Valida e normalizza ogni input lato server (tipo, lunghezza, formato).
- Query parametrizzate; mai concatenare SQL o comandi di shell.
- Escape dell'output per il contesto (HTML, JSON, SQL, shell).
- Limita dimensioni, rate e profondità delle richieste.

## Autenticazione e dati
- Password con hash lento (Argon2/bcrypt) e salt; MFA dove possibile.
- Sessioni con token casuali, scadenza e revoca; cookie HttpOnly/Secure.
- Segreti fuori dal codice (env/vault), ruotabili e mai nei log.
- TLS moderno; crittografia standard, mai algoritmi fatti in casa.

## Dipendenze e infrastruttura
- Blocca versioni e scansiona CVE (pip-audit, npm audit, Dependabot).
- Container non-root, filesystem read-only, cap drop.
- Superficie minima: chiudi porte e disabilita servizi inutili.

## Logging e risposta
- Logga eventi di sicurezza senza dati sensibili.
- Alert su errori di auth, accessi anomali e modifiche privilegiate.
- Piano di incident response: contenere, eradicare, ripristinare, lezioni.

## Done
Nessun segreto nel repo, input validati, dipendenze pulite, log e alert attivi.
