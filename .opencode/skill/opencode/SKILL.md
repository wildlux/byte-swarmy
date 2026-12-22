---
name: OpenCode
description: "Guida OpenCode (V2): config, MCP, plugin, API/SDK, service, troubleshooting. Usa docs V2 come fonte di verità."
---

# OpenCode (V2) — guida rapida

## Regole

- Fonte verità: https://opencode.ai/docs/ (V2). Non usare V1 salvo migrazione esplicita.
- Config: `opencode.json(c)` con `$schema https://opencode.ai/config.json`; globale `~/.config/opencode/opencode.json(c)`, progetto `opencode.json(c)` o `.opencode/opencode.json(c)`. Merge: direct poi .opencode (vince) poi globale.
- CLI/terminal settings: `~/.config/opencode/cli.json` (non in opencode.json).
- Reload live (no restart): `/reload` o watch automatico. Restart service solo se bloccato: `opencode service restart`.
- MCP: preferire `opencode mcp add <name> --global --url <url>`; OAuth di default (auth via `/mcps`, non via shell interattivo). Segreti via `{env:VAR}`.
- API: preferire tool built-in (`tools.opencode.*` / Code Mode). Fallback: `opencode api <method> <path>`.
- Troubleshoot: `opencode service status`, `opencode --standalone`, log `~/.local/share/opencode/log/opencode.log`; redigi segreti prima di condividere.
