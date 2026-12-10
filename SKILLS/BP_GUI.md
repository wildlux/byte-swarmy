---
id: BP_GUI
title: Best practice interfaces GUI desktop mobile web
keywords: best practice gui, interfacce grafiche, desktop mobile web, accessibility, user experience, design system
---
# Best practice — GUI desktop/mobile/web

## Code
- Separate UI/logic; components; state; events; lifecycle; testability.
- No blocking UI; worker threads; dispatch main; cancellation; retry; no leaks.
- No secrets; no invented APIs; no fake data; no external assets unless ok.
- Forms validation client + server; error; loading; empty; success; disabled.
- i18n; no shift; reduced motion; no color-only; no fake data.

## Interface
- Hierarchy; spacing; alignment; readable; contrast; icons; tokens; components.
- Keyboard; focus; screen reader; reduced motion; labels; help; error summary.
- Confirmation; shortcuts; tooltips; empty; dark mode; system theme.
- Responsive; mobile-first; breakpoints; touch; safe areas; orientation.
- Semantic HTML; ARIA only when needed; `LCP`, `CLS`, `INP`; screenshot.

## Desktop
- Windows; menu; title; shortcut; dialog; recent; save/restore; persistence.
- Close; confirmation; single instance; packaging; native conventions.
- `Qt6`, Electron/Tauri, Django admin + web; high DPI; system theme.

## Mobile
- iOS + Android + web; touch targets; keyboard; permissions; offline.
- Background; resume; notifications; deep links; share; app size; battery.
- VoiceOver/TalkBack; RTL; safe areas; orientation; localization.

## Web
- Breakpoints; responsive tables; modals; navigation; `PWA`; i18n; form errors.
- Reuse `BP_QT6`, `BP_ANDROID_IOS`, `BP_JS_WEB`, `BP_JS_DESKTOP`.

## Done
Accessibility + keyboard + screen reader + responsive + screenshot + test.
