---
id: BP_ANDROID_IOS
title: Best practice app Android/iOS (checklist)
keywords: best practice android, best practice ios, best practice mobile, linee guida mobile, checklist mobile, app android, app ios, swiftui, jetpack compose
---
# Best practice — App Android/iOS

Checklist per progettare, implementare o revisionare app mobile.

## Architettura
- Separazione UI/dominio/dati; stato unidirezionale con ViewModel.
- Moduli piccoli e testabili; dependency injection esplicita.
- Android: Kotlin + Jetpack Compose. iOS: Swift + SwiftUI.
- Gestisci lifecycle e morte del processo (stato ripristinabile).

## UX e piattaforma
- Rispetta Material Design (Android) e Human Interface Guidelines (iOS).
- Chiedi i permessi al momento dell'uso, spiegando il motivo.
- Supporta dark mode, dynamic type e screen reader.
- Layout dichiarativi; niente coordinate fisse o pixel hardcoded.

## Dati e rete
- Offline-first: cache locale e sincronizzazione con conflitti risolti.
- Timeout, retry con backoff e gestione esplicita degli errori di rete.
- Mai segreti nel codice: Keychain (iOS) / Keystore (Android).
- HTTPS ovunque; certificate pinning solo se richiesto.

## Qualità e release
- Test unitari + UI test; lint (ktlint/SwiftLint) pulito.
- Nessun lavoro pesante sul main thread.
- Evita wake lock eccessivi e memory leak.
- Versiona, firma, privacy manifest e note di release.

## Done
Compila, gira su emulatore/simulatore, permessi gestiti, offline ok, test verdi.
