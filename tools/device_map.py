#!/usr/bin/env python3
"""Mappa periferiche hardware/virtuali e suggerisce possibili applicazioni (read-only)."""
from __future__ import annotations
import argparse, json, os, platform, shutil, subprocess
from pathlib import Path

def _run(cmd: list[str]) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        out = (p.stdout or "") + ("\n" + p.stderr if p.stderr else "")
        return out.strip()
    except Exception:
        return ""

def _ls(path: str) -> list[str]:
    try:
        return sorted(os.listdir(path))
    except Exception:
        return []

def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""

def classify(name: str, props: dict) -> str:
    n = name.lower()
    virt = ["loop", "ram", "zram", "fd", "sr", "dm-", "md", "nbd", "veth", "tun", "tap", "docker", "virbr", "vbox", "vmnet", "dummy", "sit", "lo"]
    if any(n.startswith(v) or v in n for v in virt) or props.get("virtual"):
        return "virtual"
    return "hardware"

def suggest(device: dict) -> list[str]:
    t = (device.get("type") or "").lower()
    n = (device.get("name") or "").lower()
    subs = (device.get("subsystem") or "").lower()
    out = []
    if t == "disk" or subs == "block":
        out += ["storage/backup", "partizionamento", "smart/monitoring", "mount/automount"]
    if t == "net" or subs == "net":
        out += ["rete/diagnosi", "firewall", "bridge/vpn", "monitoring traffico"]
    if "usb" in subs or "usb" in n:
        out += ["dispositivo USB (seriale/storage/input)", "udev rules"]
    if "video" in n or "drm" in subs or "gpu" in n:
        out += ["display/GPU", "accelerazione video", "rendering"]
    if "snd" in n or "sound" in subs or "audio" in n:
        out += ["audio I/O", "recording/streaming"]
    if "input" in subs or "event" in n:
        out += ["tastiera/mouse/touch", "hotkey/automazione"]
    if "tty" in n or "serial" in n:
        out += ["console seriale", "debug embedded/MCU"]
    if device.get("kind") == "virtual":
        out.append("isolamento/test/lab virtuale")
    return sorted(set(out)) or ["ispezione manuale (udevadm/lshw)"]

def collect() -> dict:
    devices = []
    # block devices
    for name in _ls("/sys/class/block"):
        p = f"/sys/class/block/{name}"
        dev = {
            "name": name,
            "type": "disk",
            "subsystem": "block",
            "model": _read(f"{p}/device/model"),
            "size": _read(f"{p}/size"),
            "removable": _read(f"{p}/removable"),
            "virtual": "/virtual/" in os.path.realpath(p),
        }
        dev["kind"] = classify(name, dev)
        dev["suggested_apps"] = suggest(dev)
        devices.append(dev)
    # net
    for name in _ls("/sys/class/net"):
        p = f"/sys/class/net/{name}"
        dev = {
            "name": name,
            "type": "net",
            "subsystem": "net",
            "operstate": _read(f"{p}/operstate"),
            "mtu": _read(f"{p}/mtu"),
            "address": _read(f"{p}/address"),
            "virtual": "/virtual/" in os.path.realpath(p),
        }
        dev["kind"] = classify(name, dev)
        dev["suggested_apps"] = suggest(dev)
        devices.append(dev)
    # input
    for name in _ls("/sys/class/input"):
        if not name.startswith("event"):
            continue
        p = f"/sys/class/input/{name}"
        dev = {"name": name, "type": "input", "subsystem": "input", "model": _read(f"{p}/device/name"), "virtual": "/virtual/" in os.path.realpath(p)}
        dev["kind"] = classify(name, dev)
        dev["suggested_apps"] = suggest(dev)
        devices.append(dev)
    # gpu/drm
    for name in _ls("/sys/class/drm"):
        if "-" in name:
            continue
        p = f"/sys/class/drm/{name}"
        dev = {"name": name, "type": "gpu/display", "subsystem": "drm", "status": _read(f"{p}/status"), "virtual": "/virtual/" in os.path.realpath(p)}
        dev["kind"] = classify(name, dev)
        dev["suggested_apps"] = suggest(dev)
        devices.append(dev)
    # sound
    for name in _ls("/sys/class/sound"):
        if not name.startswith("card"):
            continue
        p = f"/sys/class/sound/{name}"
        dev = {"name": name, "type": "audio", "subsystem": "sound", "model": _read(f"{p}/device/model") or _read(f"{p}/id"), "virtual": "/virtual/" in os.path.realpath(p)}
        dev["kind"] = classify(name, dev)
        dev["suggested_apps"] = suggest(dev)
        devices.append(dev)

    extra = {}
    for cmd, key in [(["lsusb"], "lsusb"), (["lspci"], "lspci")]:
        if shutil.which(cmd[0]):
            extra[key] = _run(cmd)[:4000]
    return {
        "host": {"platform": platform.platform(), "system": platform.system(), "release": platform.release()},
        "summary": {
            "total": len(devices),
            "hardware": sum(1 for d in devices if d["kind"] == "hardware"),
            "virtual": sum(1 for d in devices if d["kind"] == "virtual"),
        },
        "devices": devices,
        "extra": extra,
    }

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--kind", choices=["all", "hardware", "virtual"], default="all")
    args = ap.parse_args()
    data = collect()
    if args.kind != "all":
        data["devices"] = [d for d in data["devices"] if d["kind"] == args.kind]
        data["summary"]["filtered"] = len(data["devices"])
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        s = data["summary"]
        print(f"host={data['host']['platform']}")
        print(f"devices total={s['total']} hardware={s['hardware']} virtual={s['virtual']}")
        for d in data["devices"]:
            apps = ", ".join(d.get("suggested_apps", [])[:3])
            print(f"- [{d['kind']}] {d['type']} {d['name']} model={d.get('model','')} -> {apps}")
    return 0

if __name__ == "__main__":
    try:
        from CORE.crash_guard import install_for_file as _install_crash_guard
        _install_crash_guard(__file__)
    except Exception:
        pass
    raise SystemExit(main())
