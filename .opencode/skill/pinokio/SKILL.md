---
name: pinokio
description: "Controllo runtime app Pinokio via `pterm` (search/status/run/open/logs/upload). Usalo per scoprire, lanciare e usare app Pinokio."
---

# Pinokio (pterm-first)

## Regole

- Usa `pterm` (non install/launch manuali). Se mancante fuori shell Pinokio: risolvi da `~/.pinokio/config.json` (`home`/bin) o `GET /pinokio/path/pterm` su 127.0.0.1:42000.
- Flusso: 1) `pterm search "<query>"` (balanced; broad solo fallback) 2) se nulla, chiedi e poi `pterm registry search` + `pterm download` 3) `pterm status`/`pterm run <ref|path>` finché `state=online` e `ready=true` (poll 2s, timeout ~180s) 4) usa API app (`ready_url` o `external_ready_urls`).
- Preferisci app già `ready/running`; per remote usa `ref` (non path locale) e `pterm upload` per file path.
- `pterm open <url>` solo se l'utente chiede UI; non esporre CLI interni app se `pterm` gestisce il launcher.
- In failure: `pterm logs ... --tail 200` + diagnosi breve; non fermare app se non richiesto.
- Mai hardcodare path/URL/token per-run nelle skill client; niente azioni distruttive/guess endpoint.
