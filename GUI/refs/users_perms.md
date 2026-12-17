# Utenti e permessi (ref)

## Diagnosi (L0)
```bash
id <user>
getent passwd <user>
getent group <group>
ls -la <path>
namei -l <path>
stat <path>
```

## Interventi (L1, mirati)
```bash
sudo usermod -aG <group> <user>   # aggiunta gruppo (non sostituire -G senza -a)
sudo chown user:group <file>      # file singolo, non ricorsivo cieco
sudo chmod 640 <file>             # minimo necessario
```

## L2 (conferma esplicita)
- `chmod -R` / `chown -R` su path ampi (`/`, `/etc`, `/var`): rischio lockout.
- rimozione utenti/chiavi SSH: verificare accesso alternativo prima.
