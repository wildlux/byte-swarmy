---
id: BP_PHP
title: Best practice PHP coding
keywords: best practice php, php coding, phpstan, psalm, phpunit, composer php
---
# Best practice — PHP

## Scaffold
- PHP version; Composer + lockfile; PSR; autoload; `strict_types=1`.
- `phpunit`/Pest; `phpstan`/`psalm`; `phpcs`; `php-cs-fixer`; `rector`.
- `.env.example`, no secrets; logging without PII; exceptions; debug off prod.

## Code
- Typed properties; return types; immutability; small functions; composition.
- Validation; sanitization; escaping; context-aware output; no invented APIs.
- SQL prepared statements; transactions; migrations; `session`; `cache`.
- `json`, `csv`, `xml`, `filesystem`, `date`, `i18n` safe handling.
- Queue; scheduler; background jobs; idempotency; retry bounded.

## Security
- XSS; CSRF; SQL injection; auth; permissions; secure cookies; `CORS`.
- `CSP`, `HTTPS`, secure headers; uploads scan + type + size; path safe.
- Password hashing (`Argon2`, `bcrypt`); rate limit; secrets; dependency scan.
- `CSRF` tokens; nonces in CMS frameworks; output escape; no `eval`.

## Done
Typecheck + tests + lint + security scan + migration test + docs verified.
