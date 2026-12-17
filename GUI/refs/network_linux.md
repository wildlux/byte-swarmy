# Rete Linux (ref)

## Diagnosi (L0)
```bash
ip -br a
ip r
ss -ltnp
ss -lunp
resolvectl status
cat /etc/resolv.conf
getent hosts <name>
curl -vI https://example.com
ping -c1 -W2 1.1.1.1
```

## DNS / NM (L0/L1)
```bash
nmcli device status
nmcli connection show
# L1: nmcli con modify + backup config; verificare con resolvectl/getent
```

## Note
- Preferire `ip/ss` a `ifconfig/netstat`.
- Cambi firewall/route sono L1/L2: backup regole, verifica reachability, piano rollback.
