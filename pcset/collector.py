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


def collect():
    if not core.IS_WIN:
        return _linux_snapshot()
    script = os.path.join(core.ROOT, "scripts", "collect.ps1")
    rc, out, err = core.ps_file(script, timeout=240)
    out = out.strip()
    i = out.find("{")
    if i < 0:
        raise RuntimeError("collect.ps1 не вернул JSON (rc=%s): %s" % (rc, (err or out)[:500]))
    data = json.loads(out[i:])
    data["isAdmin"] = core.is_admin()
    return data


def snapshot_and_save(note=""):
    snap = collect()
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
