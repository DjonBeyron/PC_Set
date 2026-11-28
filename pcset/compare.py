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
    ("gm_fps", "Игры", "Кадр CPU: средний FPS", "fps", True, lambda r: _g(r, "results", "game", "avgFps")),
    ("gm_low1", "Игры", "Кадр CPU: 1% low FPS", "fps", True, lambda r: _g(r, "results", "game", "low1Fps")),
    ("gm_stut", "Игры", "Кадр CPU: статтеры", "шт", False, lambda r: _g(r, "results", "game", "stutters")),
    ("gpu_game_fps", "Игры", "GPU сцена: средний FPS", "fps", True, lambda r: _g(r, "results", "gpu", "game", "avgFps")),
    ("gpu_game_low1", "Игры", "GPU сцена: 1% low FPS", "fps", True, lambda r: _g(r, "results", "gpu", "game", "low1Fps")),
    ("gpu_fx_fps", "Монтаж", "GPU эффекты 4K: FPS", "fps", True, lambda r: _g(r, "results", "gpu", "fx", "avgFps")),
    ("cpu_temp_max", "Нагрев", "CPU макс. температура (MT)", "°C", False, lambda r: _g(r, "stages", "cpu-mt", "sensors", "agg", "cpuTempC", "max")),
    ("cpu_clock_mt", "Нагрев", "CPU частота под нагрузкой", "MHz", True, lambda r: _g(r, "stages", "cpu-mt", "sensors", "agg", "cpuClockMHz", "avg")),
    ("cpu_power_mt", "Нагрев", "CPU мощность под нагрузкой", "W", True, lambda r: _g(r, "stages", "cpu-mt", "sensors", "agg", "cpuPowerW", "avg")),
    ("gpu_temp_max", "Нагрев", "GPU макс. температура", "°C", False, lambda r: _g(r, "stages", "gpu", "sensors", "agg", "gpuTempC", "max")),
]
META = {m[0]: m for m in METRICS}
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
        if hib and v > 0:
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
            if va > 0 and vb > 0 and grp != "Нагрев":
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
