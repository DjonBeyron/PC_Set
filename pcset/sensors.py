"""Живые датчики: постоянный процесс sensors.ps1 (LibreHardwareMonitor, если установлен), фолбэк на Linux /proc."""
import json, os, subprocess, threading, time, collections
from . import core


def _num(v, d=None):
    try:
        return float(v)
    except Exception:
        return d


def summarize(sample):
    """Из сырого сэмпла делает ключевые метрики для таймлайнов."""
    m = {}
    sens = sample.get("sensors") or []
    cpu_temps, cpu_clocks, gpu = [], [], {}
    for s in sens:
        t, n, v, hw = s["type"], s["name"], s["value"], s["hwType"]
        if hw == "Cpu":
            if t == "Temperature" and ("Package" in n or "Tctl" in n or "Tdie" in n or "Core Max" in n or "Average" in n):
                cpu_temps.append(v)
            elif t == "Temperature" and not cpu_temps:
                m.setdefault("_cpuTempAny", []).append(v)
            if t == "Clock" and "Core" in n and "Effective" not in n and "Bus" not in n:
                cpu_clocks.append(v)
            if t == "Power" and "Package" in n:
                m["cpuPowerW"] = v
            if t == "Load" and n == "CPU Total":
                m["cpuLoad"] = v
        elif hw.startswith("Gpu"):
            if t == "Temperature" and n in ("GPU Core", "GPU Hot Spot") and "gpuTempC" not in gpu:
                gpu["gpuTempC"] = v
            if t == "Clock" and n == "GPU Core":
                gpu["gpuClockMHz"] = v
            if t == "Power" and ("Package" in n or n == "GPU Power"):
                gpu["gpuPowerW"] = v
            if t == "Load" and n == "GPU Core":
                gpu["gpuLoad"] = v
    if cpu_temps:
        m["cpuTempC"] = max(cpu_temps)
    elif m.get("_cpuTempAny"):
        m["cpuTempC"] = max(m["_cpuTempAny"])
    m.pop("_cpuTempAny", None)
    if cpu_clocks:
        m["cpuClockMHz"] = round(sum(cpu_clocks) / len(cpu_clocks))
        m["cpuClockMaxMHz"] = round(max(cpu_clocks))
    m.update(gpu)
    for s in sens:
        if s["hwType"] == "Cpu" and s["type"] == "Power" and s["name"] == "CPU Platform":
            m["cpuPlatformW"] = s["value"]
        if s["hwType"] == "Battery" and s["name"] in ("Discharge Rate", "Charge Rate"):
            m["batteryRateW"] = s["value"] if s["name"] == "Charge Rate" else -s["value"]
    for s in sens:
        if s["hwType"] == "Memory" and s["hw"] == "Total Memory":
            if s["type"] == "Load" and s["name"] == "Memory":
                m["memLoadPct"] = s["value"]
            elif s["type"] == "Data" and s["name"] == "Memory Available":
                m["memAvailGB"] = s["value"]
    pc = [s["value"] for s in sens if s["hwType"] == "Cpu" and s["type"] == "Clock" and s["name"].startswith("P-Core")]
    ec = [s["value"] for s in sens if s["hwType"] == "Cpu" and s["type"] == "Clock" and s["name"].startswith("E-Core")]
    if pc:
        m["pClockMHz"] = round(sum(pc) / len(pc))
    if ec:
        m["eClockMHz"] = round(sum(ec) / len(ec))
    fans = [s["value"] for s in sens if s["type"] == "Fan"]
    if fans:
        m["fanRpm"] = max(fans)
    import re as _re
    storage = [s["value"] for s in sens if s["hwType"] == "Storage" and s["type"] == "Temperature" and _re.match(r"^(Composite )?Temperature( \d+)?$", s["name"])]  # без порогов Warning/Critical
    if storage:
        m["nvmeTempC"] = max(storage)
    thermal = sample.get("thermal") or []
    if thermal and any(z.get("tempC") for z in thermal):
        m["skinZoneC"] = max(z["tempC"] for z in thermal if z.get("tempC"))
    if thermal:
        m["thermalPassiveLimit"] = max((z.get("passiveLimit") or 0) for z in thermal)
    perf = sample.get("perf") or {}
    if perf.get("freqMHz"):
        m["cpuFreqMHz"] = perf["freqMHz"]
    if perf.get("limitPct") is not None:
        m["cpuPerfLimitPct"] = perf["limitPct"]
    if perf:
        m["cpuPerfPct"] = perf.get("performancePct")
        if "cpuLoad" not in m:
            m["cpuLoad"] = perf.get("loadPct")
    if sample.get("acpiTempC") and "cpuTempC" not in m:
        m["cpuTempC"] = max(sample["acpiTempC"])
    nv = sample.get("nvidia")
    if nv:
        p = [x.strip() for x in nv.split(",")]
        if len(p) >= 13:
            m.setdefault("gpuTempC", _num(p[0])); m.setdefault("gpuLoad", _num(p[1])); m.setdefault("gpuClockMHz", _num(p[2]))
            m.setdefault("gpuPowerW", _num(p[4]))
            m["gpuThrottle"] = {"thermal": p[9] == "Active" or p[10] == "Active", "power": p[11] == "Active", "brake": p[12] == "Active"}
    tp = sample.get("top")
    if tp:
        m["topProc"] = [{"n": x.get("n"), "p": x.get("p")} for x in (tp if isinstance(tp, list) else [tp])][:3]
    m["t"] = sample.get("t")
    m["ts"] = time.time()
    return m


class SensorHub:
    def __init__(self):
        self.proc = None
        self.latest_raw = {}
        self.latest = {}
        self.history = collections.deque(maxlen=600)  # ~10 минут
        self.log = []                                  # для бенчмарка: все сэмплы, пока включена запись
        self.recording = False
        self.lock = threading.Lock()
        self.stop = False
        self.lhm_dir = ""

    def start(self, lhm_dir=""):
        self.stop = False
        self.lhm_dir = lhm_dir
        threading.Thread(target=self._loop, daemon=True).start()

    def restart(self, lhm_dir=""):
        self.shutdown()
        time.sleep(0.5)
        self.start(lhm_dir)

    def shutdown(self):
        self.stop = True
        try:
            if self.proc:
                self.proc.kill()
        except Exception:
            pass
        self.proc = None

    def _push(self, raw):
        m = summarize(raw)
        try:
            from . import telemetry
            telemetry.append(m)   # постоянная запись на диск, не только в режиме инженера
        except Exception:
            pass
        with self.lock:
            self.latest_raw, self.latest = raw, m
            self.history.append(m)
            if self.recording:
                self.log.append(m)

    def _loop(self):
        if not core.IS_WIN:
            return self._loop_linux()
        script = os.path.join(core.ROOT, "scripts", "sensors.ps1")
        while not self.stop:
            try:
                self.proc = subprocess.Popen(
                    [core.powershell_exe(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script, "-LhmDir", self.lhm_dir],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=core.popen_flags())
                for line in self.proc.stdout:
                    if self.stop:
                        return
                    try:
                        self._push(json.loads(line.decode("utf-8", "replace")))
                    except Exception:
                        pass
            except Exception:
                pass
            time.sleep(3)

    def _loop_linux(self):
        last = None
        while not self.stop:
            try:
                with open("/proc/stat") as f:
                    v = list(map(int, f.readline().split()[1:8]))
                tot, idle = sum(v), v[3] + v[4]
                load = None
                if last:
                    dt, di = tot - last[0], idle - last[1]
                    load = round(100 * (1 - di / dt), 1) if dt else 0
                last = (tot, idle)
                self._push({"t": core.now_iso(), "lhm": False, "sensors": [], "perf": {"loadPct": load}})
            except Exception:
                pass
            time.sleep(1)

    def snapshot(self):
        with self.lock:
            return {"summary": dict(self.latest), "raw": self.latest_raw, "history": list(self.history)[-120:]}

    def record_start(self):
        with self.lock:
            self.log = []
            self.recording = True

    def record_stop(self):
        with self.lock:
            self.recording = False
            out, self.log = self.log, []
        return out


HUB = SensorHub()


def stage_summary(samples):
    """Агрегаты по стадии бенчмарка + прореженный таймлайн (<=120 точек)."""
    if not samples:
        return {"samples": 0}
    keys = ["cpuTempC", "cpuClockMHz", "cpuFreqMHz", "cpuPowerW", "cpuLoad", "cpuPerfPct", "cpuPerfLimitPct", "fanRpm", "thermalPassiveLimit", "nvmeTempC", "skinZoneC", "cpuPlatformW", "batteryRateW", "memLoadPct", "memAvailGB", "pClockMHz", "eClockMHz", "gpuTempC", "gpuClockMHz", "gpuPowerW", "gpuLoad"]
    agg = {}
    for k in keys:
        vals = [s[k] for s in samples if isinstance(s.get(k), (int, float))]
        if vals:
            agg[k] = {"avg": round(sum(vals) / len(vals), 1), "max": round(max(vals), 1), "min": round(min(vals), 1)}
            h = max(1, len(vals) // 4)
            agg[k]["first"] = round(sum(vals[:h]) / h, 1)
            agg[k]["last"] = round(sum(vals[-h:]) / h, 1)
    thr = {"thermal": any((s.get("gpuThrottle") or {}).get("thermal") for s in samples), "power": any((s.get("gpuThrottle") or {}).get("power") for s in samples)}
    step = max(1, len(samples) // 120)
    tl = [{k: s.get(k) for k in keys + ["ts"]} for s in samples[::step]]
    return {"samples": len(samples), "agg": agg, "gpuThrottle": thr, "timeline": tl}
