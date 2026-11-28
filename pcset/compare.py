"""Метрики замеров и сравнение двух прогонов (до/после)."""
import math

# key, group, label, unit, higher_is_better, extractor(run)->value
def _g(d, *path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d

def _hw(r, enc):
    d = _g(r, "results", "ff-hw", enc)
    return d.get("fps") if isinstance(d, dict) and d.get("ok") else None


METRICS = [
    ("cpu_st", "CPU", "Один поток (очки)", "pts", True, lambda r: _g(r, "results", "cpu-st", "score")),
    ("cpu_mt", "CPU", "Все потоки (очки)", "pts", True, lambda r: _g(r, "results", "cpu-mt", "score")),
    ("cpu_mt_tail", "CPU", "Устойчивая нагрузка, конец (очки)", "pts", True, lambda r: _g(r, "results", "cpu-mt", "tailRate")),
    ("cpu_mt_drop", "CPU", "Просадка под нагрузкой", "%", False, lambda r: _g(r, "results", "cpu-mt", "dropPct")),
    ("mem_read", "Память", "Чтение", "MB/s", True, lambda r: _g(r, "results", "mem", "readMBs")),
    ("mem_write", "Память", "Запись", "MB/s", True, lambda r: _g(r, "results", "mem", "writeMBs")),
    ("mem_copy", "Память", "Копирование", "MB/s", True, lambda r: _g(r, "results", "mem", "copyMBs")),
    ("mem_lat", "Память", "Задержка", "ns", False, lambda r: _g(r, "results", "mem", "latencyNs")),
    ("disk_seq_r", "Диск", "Послед. чтение", "MB/s", True, lambda r: _g(r, "results", "disk", "seqReadMBs")),
    ("disk_seq_w", "Диск", "Послед. запись", "MB/s", True, lambda r: _g(r, "results", "disk", "seqWriteMBs")),
    ("disk_seq_wmin", "Диск", "Запись: минимум (после кэша)", "MB/s", True, lambda r: _g(r, "results", "disk", "seqWriteMinMBs")),
    ("disk_seq_r8", "Диск", "Послед. чтение (очередь 8)", "MB/s", True, lambda r: _g(r, "results", "disk", "seqReadQ8MBs")),
    ("disk_seq_w8", "Диск", "Послед. запись (очередь 8)", "MB/s", True, lambda r: _g(r, "results", "disk", "seqWriteQ8MBs")),
    ("disk_4k_q1", "Диск", "4K чтение QD1", "IOPS", True, lambda r: _g(r, "results", "disk", "rand4kReadQ1Iops")),
    ("disk_4k_q16", "Диск", "4K чтение QD16", "IOPS", True, lambda r: _g(r, "results", "disk", "rand4kReadQ16Iops")),
    ("disk_4k_w", "Диск", "4K запись QD1", "IOPS", True, lambda r: _g(r, "results", "disk", "rand4kWriteQ1Iops")),
    ("lat_max", "Задержки", "Макс. пауза потока", "µs", False, lambda r: _g(r, "results", "latency", "maxGapUs")),
    ("lat_1ms", "Задержки", "Пауз > 1 мс за 10 с", "шт", False, lambda r: _g(r, "results", "latency", "gapsOver1ms")),
    ("ff_decode", "Монтаж", "Декодирование 1080p", "fps", True, lambda r: _g(r, "results", "ff-decode", "fps")),
    ("ff_effects", "Монтаж", "Эффекты (blur/sharpen/цвет)", "fps", True, lambda r: _g(r, "results", "ff-effects", "fps")),
    ("ff_x264", "Монтаж", "Экспорт H.264 1080p (CPU)", "fps", True, lambda r: _g(r, "results", "ff-x264", "fps")),
    ("ff_x264_4k", "Монтаж", "Экспорт H.264 4K (CPU)", "fps", True, lambda r: _g(r, "results", "ff-x264-4k", "fps")),
    ("ff_nvenc", "Монтаж", "Экспорт NVENC (GPU)", "fps", True, lambda r: _hw(r, "h264_nvenc")),
    ("ff_qsv", "Монтаж", "Экспорт QuickSync (GPU)", "fps", True, lambda r: _hw(r, "h264_qsv")),
    ("ff_amf", "Монтаж", "Экспорт AMD AMF (GPU)", "fps", True, lambda r: _hw(r, "h264_amf")),
    ("ae_render_s", "Монтаж", "After Effects: время рендера тяжёлой сцены", "s", False, lambda r: _g(r, "results", "ae-render", "seconds")),
    ("gm_fps", "Игры", "Кадр CPU: средний FPS", "fps", True, lambda r: _g(r, "results", "game", "avgFps")),
    ("gm_low1", "Игры", "Кадр CPU: 1% low FPS", "fps", True, lambda r: _g(r, "results", "game", "low1Fps")),
    ("gm_stut", "Игры", "Кадр CPU: статтеры", "шт", False, lambda r: _g(r, "results", "game", "stutters")),
    ("gpu_game_fps", "Игры", "GPU сцена: средний FPS", "fps", True, lambda r: _g(r, "results", "gpu", "game", "avgFps")),
    ("gpu_game_low1", "Игры", "GPU сцена: 1% low FPS", "fps", True, lambda r: _g(r, "results", "gpu", "game", "low1Fps")),
    ("gpu_fx_fps", "Монтаж", "GPU эффекты 4K: FPS", "fps", True, lambda r: _g(r, "results", "gpu", "fx", "avgFps")),
    ("idle_temp", "Простой", "Температура CPU в простое", "°C", False, lambda r: _g(r, "stages", "idle", "sensors", "agg", "cpuTempC", "avg")),
    ("idle_power", "Простой", "Мощность CPU в простое", "W", False, lambda r: _g(r, "stages", "idle", "sensors", "agg", "cpuPowerW", "avg")),
    ("idle_clock", "Простой", "Частота ядер в простое", "MHz", False, lambda r: _g(r, "stages", "idle", "sensors", "agg", "cpuClockMHz", "avg")),
    ("idle_load", "Простой", "Загрузка CPU в простое", "%", False, lambda r: _g(r, "stages", "idle", "sensors", "agg", "cpuLoad", "avg")),
    ("cpu_temp_max", "Нагрев", "CPU макс. температура (MT)", "°C", False, lambda r: _g(r, "stages", "cpu-mt", "sensors", "agg", "cpuTempC", "max")),
    ("cpu_clock_mt", "Нагрев", "CPU частота под нагрузкой", "MHz", True, lambda r: _g(r, "stages", "cpu-mt", "sensors", "agg", "cpuClockMHz", "avg")),
    ("cpu_power_mt", "Нагрев", "CPU мощность под нагрузкой", "W", True, lambda r: _g(r, "stages", "cpu-mt", "sensors", "agg", "cpuPowerW", "avg")),
    ("gpu_temp_max", "Нагрев", "GPU макс. температура", "°C", False, lambda r: _g(r, "stages", "gpu", "sensors", "agg", "gpuTempC", "max")),
]
META = {m[0]: m for m in METRICS}
NO_GROUP = {"cpu_mt_drop", "lat_max", "lat_1ms", "gm_stut", "disk_4k_w"}  # шумные/счётные метрики не входят в групповой итог (в таблице остаются)
NEUTRAL_PCT = 3.0  # разброс замера от запуска к запуску


def flatten(run):
    out = {}
    for key, grp, label, unit, hib, fn in METRICS:
        try:
            v = fn(run)
        except Exception:
            v = None
        if isinstance(v, (int, float)):
            out[key] = v
    return out


def group_scores(flat):
    """Групповой индекс: геометрическое среднее метрик группы (только «чем больше, тем лучше», > 0)."""
    groups = {}
    for key, v in flat.items():
        _, grp, _, _, hib, _ = META[key]
        if hib and v > 0 and key not in NO_GROUP:
            groups.setdefault(grp, []).append(math.log(v))
    return {g: round(math.exp(sum(l) / len(l)), 1) for g, l in groups.items() if g not in ("Нагрев",)}


def compare(a, b):
    """a = «до», b = «после». Возвращает строки и итог по группам."""
    fa, fb = flatten(a), flatten(b)
    rows, grp_ratios = [], {}
    for key, grp, label, unit, hib, _ in METRICS:
        if key not in fa and key not in fb:
            continue
        va, vb = fa.get(key), fb.get(key)
        row = {"key": key, "group": grp, "label": label, "unit": unit, "before": va, "after": vb, "higherIsBetter": hib}
        if va is not None and vb is not None and (va != 0 or vb != 0):
            if va == 0:
                pct = 100.0 if vb > 0 else 0.0
            else:
                pct = (vb - va) / abs(va) * 100.0
            better = pct if hib else -pct
            row["deltaPct"] = round(pct, 1)
            row["verdict"] = "same" if abs(pct) < NEUTRAL_PCT else ("better" if better > 0 else "worse")
            if va > 0 and vb > 0 and grp != "Нагрев" and key not in NO_GROUP:
                ratio = (vb / va) if hib else (va / vb)
                grp_ratios.setdefault(grp, []).append(math.log(ratio))
        rows.append(row)
    summary = {}
    proto_mismatch = (a.get("protocol") or 1) != (b.get("protocol") or 1)
    for g, l in grp_ratios.items():
        pct = (math.exp(sum(l) / len(l)) - 1) * 100
        summary[g] = {"pct": round(pct, 1), "verdict": "same" if abs(pct) < NEUTRAL_PCT else ("better" if pct > 0 else "worse")}
    return {"rows": rows, "summary": summary, "protocolMismatch": proto_mismatch}


def snapshot_diff(a, b):
    """Что изменилось в настройках Windows/драйверах между двумя снимками."""
    out = []
    def walk(x, y, path):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                if k in ("collectedAt", "id", "note", "topProcesses", "uptimeHours", "freePhysMB", "loadPct", "currentClockMHz", "cpuPerf", "freeGB", "tempC"):
                    continue
                walk(x.get(k), y.get(k), path + [k])
        elif x != y:
            out.append({"path": ".".join(path), "before": x, "after": y})
    walk(a or {}, b or {}, [])
    return out[:200]


# ───────────── Итоговое сравнение: первый (эталон) · предыдущий · свежий ─────────────
import os
from . import core

PROTO_SENSITIVE = {"ff_decode", "ff_effects", "ff_x264", "ff_x264_4k", "ff_nvenc", "ff_qsv", "ff_amf", "disk_seq_r8", "disk_seq_w8"}  # зависят от версии методики


def proto(run):
    p = run.get("protocol")
    if p:
        return p
    try:
        v = tuple(int(x) for x in str(run.get("appVersion", "1.0")).split("."))
    except Exception:
        v = (1, 0)
    return 2 if v >= (1, 15) else 1


def is_success(run):
    r = run.get("results") or {}
    return bool(r.get("cpu-mt") and r.get("mem")) and not run.get("errors")


def baseline_path():
    return os.path.join(core.DATA, "baseline.json")


def load_baseline():
    return core.read_json(baseline_path(), {"first": None, "byProtocol": {}}) or {"first": None, "byProtocol": {}}


def ensure_baseline(runs):
    """Эталон = самый первый успешный замер (и первый успешный на каждую версию методики). Уже записанный эталон НИКОГДА не перезаписывается."""
    b = load_baseline()
    changed = False
    for r in sorted(runs, key=lambda x: x.get("ts", "")):
        if not is_success(r):
            continue
        if not b.get("first"):
            b["first"] = r["id"]; changed = True
        k = str(proto(r))
        if k not in b["byProtocol"]:
            b["byProtocol"][k] = r["id"]; changed = True
    if changed:
        core.write_json(baseline_path(), b)
    return b


def set_baseline(run_id):
    """Только явное действие пользователя (кнопка с подтверждением)."""
    b = load_baseline()
    b["first"] = run_id
    b["manual"] = core.now_iso()
    core.write_json(baseline_path(), b)
    return b


def report3(runs):
    """runs — полные объекты замеров. Возвращает таблицу: первый · предыдущий · свежий + изменения к первому и к предыдущему."""
    runs = sorted(runs, key=lambda x: x.get("ts", ""))
    if not runs:
        return {"error": "Замеров нет"}
    base = ensure_baseline(runs)
    by_id = {r["id"]: r for r in runs}
    latest = runs[-1]
    ok_runs = [r for r in runs if is_success(r)]
    first = by_id.get(base.get("first")) or (ok_runs[0] if ok_runs else runs[0])
    prev_pool = [r for r in runs if r["id"] != latest["id"] and (is_success(r) or r is runs[-2])]
    prev = prev_pool[-1] if prev_pool else None
    lp = proto(latest)
    first_same = by_id.get(base.get("byProtocol", {}).get(str(lp))) or first
    fl, fp, ff = flatten(latest), flatten(prev) if prev else {}, {}
    fa, fs = flatten(first), flatten(first_same)
    rows, grp = [], {}
    for key, g, label, unit, hib, _ in METRICS:
        lv = fl.get(key)
        if lv is None and key not in fa and key not in fp:
            continue
        sens = key in PROTO_SENSITIVE
        fv, note = (fs.get(key), None) if sens else (fa.get(key), None)
        if sens and first_same is not first and fv is not None:
            note = "эталон этой методики: %s" % first_same["ts"][:16].replace("T", " ")
        if sens and prev is not None and proto(prev) != lp:
            pv = None
        else:
            pv = fp.get(key)
        row = {"key": key, "group": g, "label": label, "unit": unit, "hib": hib, "first": fv, "prev": pv, "latest": lv, "note": note}

        def d(a, b):
            if a is None or b is None or (a == 0 and b == 0):
                return None, None
            pct = 100.0 if a == 0 else (b - a) / abs(a) * 100.0
            better = pct if hib else -pct
            return round(pct, 1), ("same" if abs(pct) < NEUTRAL_PCT else ("better" if better > 0 else "worse"))
        row["vsFirst"], row["vFirst"] = d(fv, lv)
        row["vsPrev"], row["vPrev"] = d(pv, lv)
        for tag, a in (("first", fv), ("prev", pv)):
            if a and lv and a > 0 and lv > 0 and g != "Нагрев" and key not in NO_GROUP:
                grp.setdefault(g, {}).setdefault(tag, []).append(math.log((lv / a) if hib else (a / lv)))
        rows.append(row)
    groups = {}
    for g, dd in grp.items():
        groups[g] = {}
        for tag, l in dd.items():
            pct = (math.exp(sum(l) / len(l)) - 1) * 100
            groups[g][tag] = {"pct": round(pct, 1), "verdict": "same" if abs(pct) < NEUTRAL_PCT else ("better" if pct > 0 else "worse")}
    meta = lambda r: None if not r else {"id": r["id"], "ts": r["ts"], "label": r.get("label"), "note": r.get("note"), "phase": r.get("phase"), "appVersion": r.get("appVersion"), "protocol": proto(r), "powerPlan": (r.get("env") or {}).get("powerPlan")}
    return {"first": meta(first), "prev": meta(prev), "latest": meta(latest), "firstSameProtocol": meta(first_same), "rows": rows, "groups": groups,
            "protocolNote": (proto(first) != lp), "diagnosis": latest.get("diagnosis"), "count": len(runs), "baselineManual": base.get("manual")}
