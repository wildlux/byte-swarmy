# systemd (ref)

## Diagnosi (L0)
```bash
systemctl status <unit> --no-pager
systemctl is-enabled <unit>
systemctl list-units --type=service --state=failed
systemctl show <unit> -p ActiveState,SubState,ExecStart,FragmentPath
systemd-analyze verify /etc/systemd/system/<unit>.service
```

## Intervento (L1, reversibile)
```bash
sudo cp /etc/systemd/system/<unit>.service /etc/systemd/system/<unit>.service.bak.$(date +%s)
sudoedit /etc/systemd/system/<unit>.service
sudo systemctl daemon-reload
sudo systemctl restart <unit>
systemctl status <unit> --no-pager
```

## Note
- Dopo modifica unit: `daemon-reload`.
- Rollback: ripristina `.bak` + daemon-reload + restart.
- L2 (con conferma): `disable/mask`, cambi target, reboot.
