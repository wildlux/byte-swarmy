---
id: BP_JS_DESKTOP
title: Best practice JavaScript desktop
keywords: best practice javascript desktop, best practice desktop javascript, electron, tauri, nw.js, electron security, tauri security
---
# Best practice — JavaScript desktop

## Scaffold
- Electron, Tauri, NW.js; one runtime; version pinned; signed packaging.
- `nodeIntegration=false`; `contextIsolation=true`; `sandbox`; CSP.
- Minimal preload + `contextBridge`; validated IPC; no remote code; no secrets.
- No remote navigation; permissions; secure storage; update verification.

## Desktop GUI
- Native menus; shortcuts; keyboard; focus; screen reader; contrast.
- Font scaling; DPI; resizable; responsive min size; dark/system theme.
- Dialogs; drag-drop; recent files; autosave; persistence; multi-window.
- Single instance; lifecycle; notifications; tray; clipboard; confirmations.
- Native conventions; `window.show()`; `app.quit`; `app.exec()` not needed.

## Quality
- Unit + IPC + Playwright/Electron/Tauri test; per-OS smoke; snapshot.
- Lint + typecheck + `npm test` + `npm run build`; `npm audit`.
- No blocking UI; worker threads; cancellation; errors; telemetry without PII.
- Package Win/Mac/Linux; signing; notarization; auto-update signed.

## Done
Launch + keyboard + a11y + IPC + offline + packaging + update verified per OS.
