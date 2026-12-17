# journalctl (ref)

## Diagnosi (L0)
```bash
journalctl -u <svc> -n 200 --no-pager
journalctl -u <svc> --since "1 hour ago" --no-pager
journalctl -xe --no-pager
journalctl -b -p err --no-pager
journalctl --disk-usage
```

## Filtri utili
- `-u` unit, `-p` priorità (emerg..debug), `-b` boot, `--since/--until`.
- Segui live: `journalctl -u <svc> -f` (interattivo).

## Note
- Non scrive stato di sistema (L0).
- Pulizia log è L1/L2 a seconda (`--vacuum-time/size`) e richiede conferma.
