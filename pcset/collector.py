"""Сбор данных о ПК: Windows через scripts/collect.ps1, на Linux — урезанный режим (для разработки)."""
import json, os, platform, re
from . import core


def _linux_snapshot():
    def rd(p):
        try:
            return open(p).read()
        except Exception:
            return ""
    cpuinfo = rd("/proc/cpuinfo")
    name = (re.search(r"model name\s*:\s*(.+)", cpuinfo) or [0, "CPU"])[1]
    mem = int((re.search(r"MemTotal:\s*(\d+)", rd("/proc/meminfo")) or [0, 0])[1]) / 1048576
    n = os.cpu_count() or 1
    return {
        "os": {"caption": platform.platform(), "version": platform.release(), "build": "", "arch": platform.machine(), "uptimeHours": 0},
        "system": {"manufacturer": "dev", "model": "linux", "totalRamGB": round(mem, 1), "isLaptop": False},
        "cpu": [{"name": name, "cores": n, "threads": n, "maxClockMHz": 0, "l2KB": 0, "l3KB": 0}],
        "ram": {"totalGB": round(mem, 1), "slotsTotal": 2, "modules": [{"slot": "DIMM0", "capacityGB": round(mem, 1), "speedMHz": 3200, "configuredMHz": 2400}]},
        "gpu": [], "disks": [{"name": "dev-disk", "media": "SSD", "bus": "NVMe", "sizeGB": 100, "health": "Healthy"}],
        "volumes": [{"letter": "/", "sizeGB": 100, "freeGB": 50}], "systemDrive": "/",
        "settings": {"activePowerPlan": "dev", "powerPlans": []}, "problemDevices": [], "keyDrivers": [],
        "topProcesses": {"byMemory": [], "byCpuTime": [], "count": 0}, "startup": [], "services": [],
        "collectedAt": core.now_iso(), "devMode": True,
    }


def collect(progress=None):
    """progress(pct, label) — честный прогресс: этапы сообщает сам collect.ps1."""
    import subprocess, threading, time
    cb = progress or (lambda p, l: None)
    if not core.IS_WIN:
        for i, l in enumerate(["Система", "Процессор", "Память", "Диски"]):
            cb(i * 25, l); time.sleep(0.2)
        return _linux_snapshot()
    script = os.path.join(core.ROOT, "scripts", "collect.ps1")
    p = subprocess.Popen([core.powershell_exe(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=core.popen_flags())
    errbuf = []
    threading.Thread(target=lambda: errbuf.append(p.stderr.read().decode("utf-8", "replace")), daemon=True).start()
    threading.Timer(300, lambda: p.poll() is None and p.kill()).start()
    data = None
    for raw in p.stdout:
        line = raw.decode("utf-8", "replace").strip()
        if line.startswith("##P|"):
            _, pct, label = line.split("|", 2)
            cb(int(pct), label)
        elif line.startswith("##JSON|"):
            data = json.loads(line[7:])
    p.wait()
    if data is None:
        raise RuntimeError("collect.ps1 не вернул данные (код %s): %s" % (p.returncode, (errbuf[0] if errbuf else "")[:500]))
    cb(100, "Готово")
    data["isAdmin"] = core.is_admin()
    return data


def snapshot_and_save(note="", progress=None):
    snap = collect(progress)
    snap.setdefault("isAdmin", core.is_admin())
    sid = core.new_id("snap-")
    snap["id"] = sid
    snap["machineId"] = core.machine_id()
    snap["note"] = note
    core.write_json(os.path.join(core.ensure("snapshots"), sid + ".json"), snap)
    core.write_json(os.path.join(core.DATA, "latest_snapshot.json"), snap)
    core.add_event("snapshot", "Снимок системы" + (": " + note if note else ""), snapshotId=sid)
    return snap


def latest():
    return core.read_json(os.path.join(core.DATA, "latest_snapshot.json"))


def list_snapshots():
    d = os.path.join(core.DATA, "snapshots")
    return sorted(os.listdir(d)) if os.path.isdir(d) else []
