---
id: BP_CMS
title: Best practice CMS web
keywords: best practice cms, wordpress, drupal, joomla, cms admin, wordpress plugin, wordpress theme
---
# Best practice — CMS

## Structure
- WordPress, Drupal, Joomla, TYPO3, Magento, Laravel/Filament; one CMS.
- Themes vs plugins/modules; hooks/filters; templates; shortcodes; blocks.
- Content model; custom post types; taxonomies; meta; fields; editor; preview.
- Child theme where supported; migrations; backups; upgrade; i18n; a11y.

## Admin GUI
- Dashboard; settings; forms; validation client + server; help; errors.
- Fieldset; labels; empty states; confirmation; permissions shown; responsive.
- Block editor; shortcode render; component; metabox; widget; table; pagination.
- Search; filters; sort; bulk; audit log; `messages`; `modals`; `dialogs`.
- Front + admin responsive; keyboard; screen reader; focus; contrast; RTL.

## Security
- Least privilege; roles/capabilities; nonces; sanitize; escape; prepared SQL.
- `XSS`, `CSRF`, injection; `CSP`, `HTTPS`; secure `wp-config`/settings.
- Secrets; salts; file permissions; uploads; `robots`; `.htaccess`; scanning.
- Plugins/themes/core updates; dependency scan; secure passwords; rate limit.
- Backups; logs without PII; no secrets in repo; no inline event handlers.

## Done
Theme/plugin lint + tests + e2e + a11y + security + upgrade + render verified.
