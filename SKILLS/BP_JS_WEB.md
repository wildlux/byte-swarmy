---
id: BP_JS_WEB
title: Best practice JavaScript TypeScript web
keywords: best practice javascript, best practice js, best practice typescript, javascript web, typescript web, react, vue, svelte, next.js
---
# Best practice — JavaScript/TypeScript web

## Scaffold
- JS/TS + lockfile + build + lint + format + unit + e2e; one framework, no mixing.
- Components small; props/events; explicit state; async cancellation; error boundary.
- No `eval`, no injected HTML without sanitization; no secrets; no invented APIs.

## GUI web
- Semantic HTML; keyboard; focus; labels; field errors; required/autocomplete.
- WCAG 2.2 AA contrast; responsive mobile-first; loading/error/empty/success.
- i18n/RTL; dark mode; reduced motion; no color-only; stable layout.

## Quality
- Test unit + component + Playwright/Cypress + accessibility + responsive.
- `npm test`, `npm run build`, typecheck, `npm audit`.
- `XSS`, `CSRF`, `CSP`, auth, secure headers, safe uploads, rate limiting.
- `LCP`, `CLS`, `INP`, bundle split, image optimization, caching.

## Done
Build + typecheck + tests + a11y + security + mobile/desktop screenshots verified.
