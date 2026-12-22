---
name: sysadmin-linux
description: Skill per troubleshooting e amministrazione Linux sistemistica (systemd, journalctl, rete, storage, utenti/permessi, servizi) con diagnosi→fix minimo→verifica e guardrail L0/L1/L2. Usa per incidenti/diagnosi Linux, servizi rotti, rete, dischi, permessi, hardening.
---

# Sysadmin Linux — diagnosi e fix sicuro

Flusso: **diagnosi (L0) → ipotesi → fix minimo (L1) → verifica → rollback note**.

## Guardrail / Matrice rischio
| Livello | Azione | Esempi | Regola |
|---|---|---|---|
| **L0 read-only** | diagnosi, nessuna modifica | `systemctl status`, `journalctl`, `ss/ip/df/lsblk/ps/id/ls` | default; sicuro |
| **L1 reversibile** | modifica minima con rollback | edit config + `cp .bak.$(date +%s)`, `systemctl restart`, `mkdir/chown` mirato, `--dry-run` | backup+diff+verifica; no wildcard ciechi |
| **L2 rischio** | distruttivo/irreversibile/sicurezza | `rm -rf`, `mkfs/dd/wipefs`, `reboot/shutdown`, `iptables -F`, `chmod -R`/`chown -R` ampi, credenziali/firewall | **STOP**: conferma esplicita + piano rollback + impatto |

- Mai inventare flag/comandi: usa `--help`/man/ref. Non eseguire L2 automaticamente.
- Mappa `run_bash`/policy: L0 ok; L1 solo se richiesto dal fix e reversibile; L2 blocca finché l'utente conferma.

## Checklist
1. Raccogli sintomo + contesto (cosa è cambiato, quando, impatto).
2. Diagnosi L0: stato, log, risorse, rete, permessi.
3. Formula ipotesi (1-2 cause probabili) e prova minima.
4. Fix minimo L1: backup (`cp file file.bak.$(date +%s)`), modifica, diff.
5. Verifica post-fix (stesso comando/check che falliva) + osserva log.
6. Se non verificato: rollback dal backup; non dichiarare "risolto".

## Comandi L0 (esempi)
```bash
systemctl status <svc> --no-pager
journalctl -u <svc> -n 100 --no-pager
ss -ltnp; ip -br a; ip r; resolvectl status
lsblk -f; df -h; findmnt
ps aux --sort=-%mem | head
id; ls -la <path>; namei -l <path>
```

## Refs
Vedi `GUI/refs/systemd.md`, `journalctl.md`, `network_linux.md`, `storage_linux.md`, `users_perms.md`.

## Router / anti-allucinazione (deterministico)
```bash
python3 tools/sysadmin_route.py --task "..." --json
```
- Se `sysadmin=true`: usa skill `sysadmin-linux` + refs sopra.
- Prompt anti-allucinazione: "Usa solo comandi Linux reali; verifica con --help/man; preferisci L0 read-only; L1 con backup+verifica; L2 solo con conferma esplicita. Non inventare flag."
