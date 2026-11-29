"""Постоянная телеметрия: датчики пишутся на диск всё время, пока работает приложение (не только в режиме инженера).
Файлы data/telemetry/YYYYMMDD.jsonl, 1 запись в 2 с, хранится 4 суток. По ним строятся история, поиск «скачков» температуры и сводка для логов."""
import json, os, statistics, threading, time
from . import core

_lock = threading.Lock()
_n = [0]
KEEP_DAYS = 4


def tdir():
    return core.ensure("telemetry")


def _short(m):
    d = {"t": int(m.get("ts") or time.time())}
    for k, s in (("cpuTempC", "T"), ("cpuPowerW", "W"), ("cpuLoad", "L"), ("cpuClockMHz", "C"), ("memLoadPct", "M"), ("nvmeTempC", "N"), ("cpuPlatformW", "P"), ("gpuTempC", "G")):
        v = m.get(k)
        if isinstance(v, (int, float)):
            d[s] = round(v, 1)
    tp = m.get("topProc")
    if tp:
        d["p"] = [[x["n"], x["p"]] for x in tp[:2]]
    return d


def append(m):
    _n[0] += 1
    if _n[0] % 2:       # каждый второй сэмпл (≈ раз в 2 с)
        return
    try:
        line = json.dumps(_short(m), ensure_ascii=False, separators=(",", ":"))
        fn = os.path.join(tdir(), time.strftime("%Y%m%d") + ".jsonl")
        with _lock:
            with open(fn, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        pass


def prune():
    try:
        lim = time.time() - KEEP_DAYS * 86400
        for f in os.listdir(tdir()):
            p = os.path.join(tdir(), f)
            if f.endswith(".jsonl") and os.path.getmtime(p) < lim:
                os.remove(p)
    except Exception:
        pass


def load(since):
    out = []
    d = tdir()
    for f in sorted(os.listdir(d)):
        if not f.endswith(".jsonl"):
            continue
        p = os.path.join(d, f)
        if os.path.getmtime(p) < since:
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        x = json.loads(line)
                    except Exception:
                        continue
                    if x.get("t", 0) >= since:
                        out.append(x)
        except Exception:
            pass
    return out


def spikes(rows, min_jump=15):
    """Скачок: температура на ≥ min_jump °C выше медианы предыдущих 10 записей. Подряд идущие записи объединяются в одно событие."""
    ev, cur = [], None
    for i, x in enumerate(rows):
        T = x.get("T")
        if T is None or i < 10:
            continue
        prev = [y["T"] for y in rows[i - 10:i] if y.get("T") is not None]
        if len(prev) < 5:
            continue
        base = statistics.median(prev)
        if T - base >= min_jump:
            if cur and x["t"] - cur["t_end"] <= 6:
                cur["t_end"] = x["t"]
                if T > cur["peak"]:
                    cur.update(peak=T, W=x.get("W"), C=x.get("C"), L=x.get("L"), top=x.get("p"))
            else:
                cur = {"t": x["t"], "t_end": x["t"], "base": round(base), "peak": T, "W": x.get("W"), "C": x.get("C"), "L": x.get("L"), "top": x.get("p")}
                ev.append(cur)
    return ev


def query(range_sec=3600, points=240):
    now = time.time()
    rows = load(now - range_sec)
    if not rows:
        return {"points": [], "spikes": [], "count": 0, "range": range_sec}
    step = max(1, len(rows) // points)
    pts = []
    for i in range(0, len(rows), step):
        ch = rows[i:i + step]
        g = lambda k, f: (f([c[k] for c in ch if c.get(k) is not None]) if any(c.get(k) is not None for c in ch) else None)
        pts.append({"t": ch[0]["t"], "T": g("T", max), "Tavg": g("T", lambda v: round(sum(v) / len(v), 1)), "W": g("W", max), "L": g("L", max), "C": g("C", max), "M": g("M", max)})
    sp = spikes(rows)
    trig = {}
    for s in sp:
        for nm, pc in (s.get("top") or [])[:1]:
            trig[nm] = trig.get(nm, 0) + 1
    return {"points": pts, "spikes": sp[-40:], "spikeCount": len(sp), "triggers": sorted(trig.items(), key=lambda kv: -kv[1])[:8], "count": len(rows), "range": range_sec}


def summary(hours=24):
    """Сводка для логов: почасовые агрегаты + скачки + кто их вызывает."""
    now = time.time()
    rows = load(now - hours * 3600)
    byh = {}
    for x in rows:
        byh.setdefault(time.strftime("%m-%d %H:00", time.localtime(x["t"])), []).append(x)
    hourly = []
    for h, ch in sorted(byh.items()):
        def agg(k):
            v = [c[k] for c in ch if c.get(k) is not None]
            return {"avg": round(sum(v) / len(v), 1), "max": max(v), "min": min(v)} if v else None
        hourly.append({"hour": h, "n": len(ch), "T": agg("T"), "W": agg("W"), "L": agg("L"), "C": agg("C"), "M": agg("M"), "secOver90": sum(1 for c in ch if (c.get("T") or 0) >= 90) * 2})
    sp = spikes(rows)
    trig = {}
    for s in sp:
        for nm, pc in (s.get("top") or [])[:1]:
            trig[nm] = trig.get(nm, 0) + 1
    return {"hours": hours, "samples": len(rows), "hourly": hourly[-48:], "spikeCount": len(sp), "spikes": sp[-60:], "spikeTriggers": sorted(trig.items(), key=lambda kv: -kv[1])[:10]}
