# Storage Linux (ref)

## Diagnosi (L0)
```bash
lsblk -f
df -hT
findmnt --verify
mount | column -t
du -xh /var | sort -h | tail
lsof +L1  # file cancellati ma aperti (spazio "fantasma")
```

## Interventi (L1)
- Pulizia file log/cache noti con backup/rotazione (non `rm -rf` cieco).
- fstab: **sempre backup** prima, `findmnt --verify`, test con `mount -a` in ambiente sicuro.

## L2 (solo conferma esplicita)
- `mkfs`, `dd`, `wipefs`, repartizionamento, `rm -rf` su mountpoint. Rischio perdita dati.
