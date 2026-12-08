#!/usr/bin/env python3
"""Ventole — controllo ventole notebook via nbfc + pkexec.

Uso:
    .venv/bin/python VENTOLA/ventola.py

- La temperatura è letta dai sensori (nessun permesso richiesto).
- I comandi root passano da `pkexec`: dialog password KDE.
- Bottoni: MAX 95% (tutte le ventole) · AUTO · OFF 0% · Stop servizio.
- Stato best-effort: mostra tutte le ventole riportate da nbfc.
"""

import glob
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QProcess, QTimer
from PyQt6.QtWidgets import (
    QApplication, QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

# Il 15-cb0xx non ha un profilo nativo nei config NBFC-Linux. Il profilo
# HP Pavilion 17 usa la stessa interfaccia ACPI del nostro modello
# (\_TZ.TZ01.FRSP / EC SFAN) ed è quello che controlla davvero le ventole.
FAN_PROFILE = "HP Pavilion 17 Notebook PC"


def _hwmon_temp(name: str) -> list[float]:
    vals = []
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if Path(d, "name").read_text().strip() != name:
                continue
            for p in glob.glob(f"{d}/temp*_input"):
                vals.append(float(Path(p).read_text().strip()) / 1000.0)
        except (OSError, ValueError):
            continue
    return vals


def cpu_core_temp() -> float:
    """Temp CPU vera (°C): max per-core coretemp (dinamica)."""
    vals = _hwmon_temp("coretemp")
    return max(vals) if vals else 0.0


def hottest_zone() -> tuple[float, str]:
    """(temp, nome) della zona termica più calda."""
    best = (0.0, "?")
    for z in glob.glob("/sys/class/thermal/thermal_zone*"):
        try:
            t = float(Path(z, "temp").read_text().strip()) / 1000.0
            name = Path(z, "type").read_text().strip()
            if t > best[0]:
                best = (t, name)
        except (OSError, ValueError):
            continue
    return best


def gpu_temp() -> float:
    """Temp GPU NVIDIA (°C) via nvidia-smi; 0.0 se non disponibile.

    NBFC legge la ventola GPU dai sensori coretemp (nvidia-ml assente su
    questa macchina): questa lettura è solo informativa, non pilota nbfc.
    """
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2, check=False).stdout
        vals = [float(x.strip()) for x in out.splitlines() if x.strip()]
        return max(vals) if vals else 0.0
    except Exception:
        return 0.0


def nbfc_status() -> str:
    """Testo di `nbfc status -a` (stringa vuota se nbfc non risponde)."""
    try:
        return subprocess.run(
            ["nbfc", "status", "-a"], capture_output=True, text=True,
            timeout=2, check=False).stdout
    except Exception:
        return ""


def parse_selected_config(status: str) -> str:
    """Estrae il nome del profilo NBFC selezionato."""
    for line in status.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        if key.strip() == "Selected Config Name":
            return val.strip()
    return ""


def parse_fans(status: str) -> list[dict]:
    """Estrae le ventole dall'output di `nbfc status -a` (best-effort)."""
    fans = []
    current = {}
    for line in status.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if key == "Fan Display Name":
            if current:
                fans.append(current)
            current = {"name": val}
        elif key in ("Target Fan Speed", "Current Fan Speed", "Auto Control Enabled",
                     "Temperature"):
            current[key] = val
    if current and "name" in current:
        fans.append(current)
    return fans


def nbfc_fans() -> list[dict]:
    """Legge stato ventole da `nbfc status -a` (best-effort)."""
    return parse_fans(nbfc_status())


def _current_text(value: str | None) -> str:
    """La lettura 0.00 di NBFC su questo HP non è un RPM né un duty."""
    if value in (None, "", "0", "0.0", "0.00"):
        return "n/d"
    return f"{value}%"


def build_root_command(what: str) -> str:
    """Comando shell (da eseguire come root) per un pulsante di VENTOLA.

    Prima di ogni comando di controllo verifica il profilo NBFC: se è
    quello sbagliato lo corregge e riavvia il servizio. Così il programma
    continua a funzionare anche dopo un riavvio o un cambio di profilo.
    """
    if what == "stop":
        return "nbfc stop"
    actions = {
        "start & set": "nbfc start && nbfc set -s 95",
        "start & auto": "nbfc start && nbfc set -a",
        "start & off": "nbfc start && nbfc set -s 0",
    }
    action = actions[what]
    ensure = (
        'cur=$(nbfc status -a 2>/dev/null | '
        'sed -n "s/^Selected Config Name *: //p"); '
        f'if [ "$cur" != "{FAN_PROFILE}" ]; then '
        f'nbfc config -s "{FAN_PROFILE}" && '
        'systemctl restart nbfc_service 2>/dev/null || nbfc restart; '
        'sleep 2; fi; '
    )
    return ensure + action


def root_cmd(sh: str) -> list:
    """Comando con privilegi via pkexec (dialog password KDE)."""
    return ["pkexec", "sh", "-c", sh]


class FanControl(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ventole — nbfc")
        self._proc: QProcess | None = None

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        self.temp = QLabel("CPU: …")
        self.temp.setStyleSheet("font-size: 34px; font-weight: 600;")
        lay.addWidget(self.temp)

        self.zone = QLabel("…")
        self.zone.setStyleSheet("color: gray;")
        lay.addWidget(self.zone)
        self.state = self.zone  # compat test/nomi precedenti

        self.gpu = QLabel("GPU: …")
        self.gpu.setStyleSheet("color: gray;")
        lay.addWidget(self.gpu)

        self.fans_label = QLabel("Ventole: …")
        self.fans_label.setWordWrap(True)
        lay.addWidget(self.fans_label)

        self.profile_label = QLabel("Profilo NBFC: …")
        self.profile_label.setWordWrap(True)
        self.profile_label.setStyleSheet("color: gray;")
        lay.addWidget(self.profile_label)

        grid = QGridLayout()
        self.btn_max = QPushButton("MAX 95% (tutte)")
        self.btn_auto = QPushButton("AUTO")
        self.btn_off = QPushButton("OFF 0%")
        self.btn_stop = QPushButton("Stop servizio")
        for b in (self.btn_max, self.btn_auto, self.btn_off, self.btn_stop):
            b.setMinimumHeight(44)
        grid.addWidget(self.btn_max, 0, 0)
        grid.addWidget(self.btn_auto, 0, 1)
        grid.addWidget(self.btn_off, 1, 0)
        grid.addWidget(self.btn_stop, 1, 1)
        lay.addLayout(grid)

        self.msg = QLabel("Pronto. Ti chiede la password al primo comando.")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)

        self.btn_max.clicked.connect(lambda: self._run("start & set", True))
        self.btn_auto.clicked.connect(lambda: self._run("start & auto", True))
        self.btn_off.clicked.connect(lambda: self._run("start & off", True))
        self.btn_stop.clicked.connect(lambda: self._run("stop", True))

        self.t = QTimer(self)  # UN solo timer
        self.t.timeout.connect(self._tick)
        self.t.start(2000)
        self._tick()

    def _tick(self) -> None:
        cpu = cpu_core_temp()
        hot, hot_name = hottest_zone()
        self.temp.setText(f"CPU {cpu:.1f}°C")
        if cpu >= 80:
            self.temp.setStyleSheet("font-size: 34px; font-weight: 600; color: #b91c1c;")
        elif cpu >= 60:
            self.temp.setStyleSheet("font-size: 34px; font-weight: 600; color: #b45309;")
        else:
            self.temp.setStyleSheet("font-size: 34px; font-weight: 600; color: #15803d;")

        warn = ""
        if hot >= 95.0 and cpu < 80:
            warn = " — satura (sensore DPTF noto difettoso)"
        self.zone.setText(f"zona più calda: {hot_name} {hot:.1f}°C{warn}")

        gpu = gpu_temp()
        self.gpu.setText(
            f"GPU {gpu:.1f}°C (nvidia-smi)" if gpu > 0 else "GPU: n/d")

        status = nbfc_status()
        fans = parse_fans(status)
        selected = parse_selected_config(status)
        if selected == FAN_PROFILE:
            self.profile_label.setText(f"Profilo NBFC: {selected} (corretto)")
            self.profile_label.setStyleSheet("color: #15803d;")
        elif selected:
            self.profile_label.setText(
                f"⚠ Profilo NBFC: {selected} — premi MAX 95% per correggerlo")
            self.profile_label.setStyleSheet("color: #b45309;")
        else:
            self.profile_label.setText("Profilo NBFC: n/d")
            self.profile_label.setStyleSheet("color: gray;")

        if fans:
            lines = []
            has_gpu_fan = False
            for f in fans:
                name = f.get("name", "?")
                tgt = f.get("Target Fan Speed", "?")
                cur = _current_text(f.get("Current Fan Speed"))
                auto = f.get("Auto Control Enabled", "?")
                t = f.get("Temperature")
                tpart = f" | temp nbfc {t}°C" if t else ""
                lines.append(f"{name}: target {tgt}% | lettura {cur} | auto {auto}{tpart}")
                if "gpu" in str(name).lower():
                    has_gpu_fan = True
            note = ""
            if has_gpu_fan:
                note = ("\nNota: la fan GPU è pilotata dai sensori CPU "
                        "(nvidia-ml non disponibile); la temp GPU sopra è "
                        "solo informativa.")
            if any(_current_text(f.get("Current Fan Speed")) == "n/d"
                   for f in fans):
                note += ("\nLettura 'n/d': su questo HP NBFC non espone gli RPM; "
                         "il target viene comunque applicato via EC.")
            self.fans_label.setText("Ventole:\n" + "\n".join(lines) + note)
        else:
            self.fans_label.setText("Ventole: stato nbfc non disponibile")

    def _run(self, what: str, _root: bool) -> None:
        cmd = root_cmd(build_root_command(what))
        if self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning:
            self.msg.setText("Un comando è già in corso…")
            return
        p = QProcess(self)
        p.finished.connect(lambda code, _s, w=what: self._done(code, w))
        self._proc = p
        for b in (self.btn_max, self.btn_auto, self.btn_off, self.btn_stop):
            b.setEnabled(False)
        self.msg.setText("Autorizza nel dialog di KDE…")
        p.start(cmd[0], cmd[1:])

    def _done(self, code: int, what: str) -> None:
        for b in (self.btn_max, self.btn_auto, self.btn_off, self.btn_stop):
            b.setEnabled(True)
        labels = {
            "start & set": "Ventole al 95% (tutte)",
            "start & auto": "Controllo automatico",
            "start & off": "Ventole spente",
            "stop": "Servizio nbfc fermato",
        }
        if code == 0:
            self.msg.setText(f"OK: {labels[what]}")
            self._tick()
        elif code in (126, 127):
            self.msg.setText("Autorizzazione annullata o pkexec assente.")
        else:
            self.msg.setText(f"Comando fallito (exit {code}). Controlla `nbfc status -a`.")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = FanControl()
    w.show()
    sys.exit(app.exec())
