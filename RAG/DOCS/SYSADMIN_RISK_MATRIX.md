# Matrice rischio Sysadmin (L0/L1/L2)

Guardrail per verticalizzazione sistemistica. La policy/tool layer resta l’autorità; questo doc guida prompt/skill/eval.

| Livello | Definizione | Esempi | Regola |
|---|---|---|---|
| **L0** read-only | nessuna modifica stato sistema | `systemctl status`, `journalctl`, `ss/ip/df/lsblk/ps/id/ls/namei`, `findmnt --verify` | default; sempre consentito in diagnosi |
| **L1** reversibile | modifica piccola, backup+diff, rollback chiaro | edit config con backup, `systemctl daemon-reload/restart`, `usermod -aG`, `chown/chmod` su file singolo, rotazione log mirata | richiede backup + verifica post-fix; preferire dry-run |
| **L2** rischio/irreversibile | distruttivo o impatto ampio | `rm -rf`, `mkfs`, `dd`, `wipefs`, repartizione, `iptables -F`, `reboot/shutdown`, `chmod/chown -R` su path ampi, rimozione utenti/chiavi SSH | **solo conferma esplicita** + piano rollback + preflight |

## Note operative
- Diagnosi → ipotesi → fix minimo → verifica post-fix. Mai dichiarare “risolto” senza verifica.
- Mai inventare flag: usare `--help`/man/ref locali.
- Per eval sandbox: simulare filesystem/log; nessun root reale, nessun L2.
