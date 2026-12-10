---
id: BP_DJANGO
title: Best practice Django web
keywords: best practice django, django admin, django forms, django rest, drf, django orm
---
# Best practice — Django

## Project
- `settings`; env; secrets; `ALLOWED_HOSTS`; apps; URLs; middleware.
- Migrations; ORM; `ModelForm`; `Form`; templates; static; media; i18n.
- `pytest-django`; `factory_boy`; `ruff`; `mypy`; `coverage`; `pre-commit`.

## ORM + views
- `QuerySet`; `F`; `Q`; `Count`; `Sum`; `Exists`; `annotate`.
- `select_related`; `prefetch_related`; N+1; transactions; `atomic`.
- `ForeignKey`; `ManyToMany`; `on_delete`; `related_name`; `Meta`; constraints.
- FBV/CBV; `ListView`; `DetailView`; `CreateView`; `UpdateView`; `DeleteView`.
- `LoginRequiredMixin`; `PermissionRequiredMixin`; `messages`.
- Form fields; `help`; `label`; errors; widgets.

## Admin + API
- `ModelAdmin`; inlines; `list_display`; `list_filter`; `search_fields`.
- `fieldsets`; `readonly_fields`; `actions`; permission methods.
- `DRF`; `ModelSerializer`; `ViewSet`; `APIView`; `OpenAPI`; auth; throttling.
- `HTMX`, Hotwire, or separate JS frontend; no framework mixing without check.

## Security + GUI
- `CSRF`, XSS; injection; `SESSION_COOKIE_*`, `CSRF_COOKIE_*`.
- `SECURE_SSL_REDIRECT`, HSTS, `X_FRAME_OPTIONS`, `SECURE_*`; `CSP`.
- `DEBUG=false`; `SECRET_KEY`; `Argon2`; `AUTH_PASSWORD_VALIDATORS`.
- `CORS`; object permissions; uploads; `MEDIA_ROOT`; logs without PII.
- Responsive; keyboard; focus; screen reader; contrast; empty/error/loading;
  help; confirmation; dark mode; `verbose_name`, `help_text`.

## Done
Tests + migrations + lint + typecheck + a11y + security + no N+1 verified.
