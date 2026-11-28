"""Оркестратор бенчмарка: нативный pcbench.exe (C#), ffmpeg-тесты «монтажа», GPU (WebGL из браузера), запись датчиков."""
import json, os, re, subprocess, threading, time, hashlib, shutil, glob
from . import core, sensors, components

SUITES = {
    "cpu":     {"label": "CPU (1 поток + все потоки, устойчивость)", "stages": ["cpu-st", "cpu-mt"]},
    "mem":     {"label": "Память (пропускная способность, задержка)", "stages": ["mem"]},
    "disk":    {"label": "Диск (послед., 4K, устойчивая запись)", "stages": ["disk"]},
    "latency": {"label": "Задержки системы (лаги, DPC, планировщик)", "stages": ["latency"]},
    "edit":    {"label": "Монтаж: ffmpeg (декод/эффекты/экспорт/HW-энкодеры)", "stages": ["ff-decode", "ff-effects", "ff-x264", "ff-x264-4k", "ff-hw"]},
    "ae":      {"label": "After Effects: рендер тяжёлой сцены (aerender, нужен AE)", "stages": ["ae-render"]},
    "idle":    {"label": "Простой: температура/мощность/частота без нагрузки (≈1,5 мин) — не трогайте ПК", "stages": ["idle"]},
    "gamecpu": {"label": "Игры: только симуляция кадра на CPU (без браузера)", "stages": ["game"]},
    "game":    {"label": "Игры: симуляция кадра CPU + 3D-сцена GPU (WebGL)", "stages": ["game", "gpu"]},
}
PROTOCOL = 2   # версия методики замера: 2 = ffmpeg с высоким приоритетом, диск с очередью 8, остывание между этапами
DEFAULT_SUITES = ["cpu", "mem", "disk", "latency", "edit", "game"]

STAGE_INFO = {
    "prepare": ("Подготовка", "Готовлю тестовое видео 1080p для монтажных тестов", "CPU"),
    "snapshot": ("Снимок системы", "Собираю данные о железе и настройках (нужны для сравнения)", "—"),
    "cpu-st": ("CPU: один поток", "Нагружен ОДИН поток: целые числа, матрицы, SHA-256, AES, gzip — по очереди. Показывает скорость одного ядра на максимальной частоте", "CPU"),
    "cpu-mt": ("CPU: все потоки (устойчивость)", "Нагружены ВСЕ логические процессоры смесью int/float/SHA/gzip. Видно, как падают мощность и скорость при нагреве (троттлинг)", "CPU"),
    "mem": ("Память", "4 потока читают, пишут и копируют массивы по 128 МБ; отдельно — задержка случайного доступа", "ОЗУ"),
    "disk": ("Диск", "На системном диске создаётся файл: последовательные блоки 1 МБ (очередь 1 и 8), случайные 4K — без кэша Windows", "ДИСК"),
    "latency": ("Задержки системы", "Один поток 10 с следит за паузами (драйверы, антивирус, планировщик) + проверка таймера Sleep(1)", "CPU"),
    "ff-decode": ("Монтаж: декодирование 1080p", "ffmpeg декодирует видео 1080p — как предпросмотр на таймлайне", "CPU"),
    "ff-effects": ("Монтаж: эффекты", "ffmpeg: размытие, резкость, цветокоррекция, масштаб — как эффекты в After Effects/Premiere", "CPU"),
    "ff-x264": ("Монтаж: экспорт H.264 1080p", "ffmpeg кодирует видео 1080p на процессоре (x264, режим medium)", "CPU"),
    "ff-x264-4k": ("Монтаж: экспорт 4K", "ffmpeg масштабирует до 4K и кодирует на процессоре", "CPU"),
    "ff-hw": ("Монтаж: аппаратные кодеры", "Пробую кодирование видеокартой: NVENC / QuickSync / AMF (что есть)", "GPU"),
    "ae-render": ("After Effects: рендер тяжёлой сцены", "Сначала собирается тестовая сцена (шумы, размытие, смещение, свечение, motion blur), затем aerender рендерит её на всех ядрах. Измеряется время — главный показатель для монтажа", "CPU"),
    "idle": ("Простой ПК", "Ничего не нагружаем: 20 с на успокоение, затем запись температуры, мощности, частоты и список процессов, которые грузят CPU в простое. НЕ ТРОГАЙТЕ ПК", "—"),
    "game": ("Игры: симуляция кадра", "6000 объектов, физика и «ИИ» на всех ядрах, считается FPS и 1% low", "CPU"),
    "gpu": ("GPU: игровая сцена и 4K-эффекты", "В окне браузера: 800 тыс. треугольников с освещением 1080p, затем blur+цвет на кадре 4K. Вкладку не сворачивать", "GPU"),
}
JOB = {"state": "idle"}  # idle|running|done|error|cancelled
_job_lock = threading.Lock()
_cancel = threading.Event()
_gpu_result = {"ev": threading.Event(), "data": None}


def bench_dir():
    return core.ensure("bench")


def runs_dir():
    return core.ensure("runs")


# ───────── сборка pcbench.exe ─────────
def find_csc():
    if not core.IS_WIN:
        import shutil as sh
        return sh.which("mcs")
    for base in (r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319", r"C:\Windows\Microsoft.NET\Framework\v4.0.30319"):
        p = os.path.join(base, "csc.exe")
        if os.path.exists(p):
            return p
    return None


def build_exe():
    src = os.path.join(core.ROOT, "bench", "pcbench.cs")
    h = hashlib.sha256(open(src, "rb").read()).hexdigest()[:10]
    out = os.path.join(core.ensure("bin"), "pcbench-%s.exe" % h)
    if os.path.exists(out):
        return out, h
    csc = find_csc()
    if not csc:
        raise RuntimeError("Не найден компилятор C# (csc.exe из .NET Framework 4.x)")
    rc, so, se = core.run([csc, "/nologo", "/optimize+", "/platform:anycpu", "/out:" + out, src], timeout=120)
    if rc != 0 or not os.path.exists(out):
        raise RuntimeError("Сборка pcbench не удалась: " + (so + se)[:800])
    return out, h


def _runner(exe):
    return [exe] if core.IS_WIN else ["mono", exe]


def run_native(exe, test, **kw):
    """Запустить тест pcbench, вернуть (result, ticks). Опрашивает отмену."""
    cmd = _runner(exe) + [test] + ["%s=%s" % kv for kv in kw.items()]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=core.popen_flags())
    ticks, result, err = [], None, None
    for line in p.stdout:
        if _cancel.is_set():
            p.kill()
            raise RuntimeError("cancelled")
        try:
            ev = json.loads(line.decode("utf-8", "replace"))
        except Exception:
            continue
        if ev.get("ev") == "tick":
            ticks.append(ev)
            JOB["tick"] = ev
            JOB.setdefault("ticks", []).append(ev)
            del JOB["ticks"][:-300]
        elif ev.get("ev") == "result":
            result = ev
        elif ev.get("ev") == "error":
            err = ev.get("msg")
    p.wait()
    if err:
        raise RuntimeError(err)
    if result is None:
        raise RuntimeError("тест %s не вернул результат: %s" % (test, p.stderr.read().decode("utf-8", "replace")[:300]))
    return result


# ───────── ffmpeg ─────────
def ff_run(ffmpeg, args, timeout=300):
    """Запуск ffmpeg с -progress; возвращает dict(frames, wall, fps, ok, err)."""
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-progress", "pipe:1", "-nostats"] + args
    t0 = time.time()
    # высокий приоритет: иначе Windows 11 может загнать фоновый процесс без окна в режим энергосбережения (EcoQoS)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=core.popen_flags() | (0x00000080 if core.IS_WIN else 0))
    frames = 0
    err_buf = []
    th = threading.Thread(target=lambda: err_buf.append(p.stderr.read().decode("utf-8", "replace")), daemon=True)
    th.start()
    for line in p.stdout:
        if _cancel.is_set():
            p.kill()
            raise RuntimeError("cancelled")
        m = re.match(rb"frame=\s*(\d+)", line)
        if m:
            frames = int(m.group(1))
            el = max(0.001, time.time() - t0)
            JOB.setdefault("ticks", []).append({"ev": "tick", "t": round(el, 1), "fps": round(frames / el, 1)})
            del JOB["ticks"][:-300]
        if time.time() - t0 > timeout:
            p.kill()
            break
    p.wait()
    th.join(2)
    wall = time.time() - t0
    ok = p.returncode == 0 and frames > 0
    return {"ok": ok, "frames": frames, "wall": round(wall, 2), "fps": round(frames / wall, 2) if wall > 0 else 0, "err": "" if ok else (err_buf[0] if err_buf else "")[:300]}


def ff_source(ffmpeg):
    """Генерируем один раз детерминированный «тяжёлый» исходник 1080p30 (10 с) — как реальный отснятый материал."""
    d = bench_dir()
    path = os.path.join(d, "source_1080p30_v1.mp4")
    if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
        return path
    vf = "mandelbrot=size=1920x1080:rate=30:maxiter=400,noise=alls=14:allf=t:all_seed=1234,format=yuv420p"
    r = ff_run(ffmpeg, ["-f", "lavfi", "-i", vf, "-t", "10", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", path], timeout=300)
    if not r["ok"]:
        raise RuntimeError("не удалось создать исходник: " + r["err"])
    return path


def ff_hw_encoders(ffmpeg):
    rc, out, err = core.run([ffmpeg, "-hide_banner", "-encoders"], timeout=30)
    return [e for e in ("h264_nvenc", "hevc_nvenc", "h264_qsv", "hevc_qsv", "h264_amf", "hevc_amf") if e in out]


def stage_ffmpeg(stage, ffmpeg, src):
    n = "-threads"
    if stage == "ff-decode":
        r = ff_run(ffmpeg, ["-i", src, "-f", "null", "-"])
        return {"fps": r["fps"], "frames": r["frames"], "ok": r["ok"], "err": r["err"]}
    if stage == "ff-effects":  # цепочка «как в AE/Premiere»: размытие, резкость, цвет, масштаб
        r = ff_run(ffmpeg, ["-i", src, "-vf", "gblur=sigma=6,unsharp=5:5:1.2,eq=contrast=1.1:saturation=1.25,scale=1280:720", "-f", "null", "-"])
        return {"fps": r["fps"], "frames": r["frames"], "ok": r["ok"], "err": r["err"]}
    if stage == "ff-x264":
        out = os.path.join(bench_dir(), "out_x264.mp4")
        r = ff_run(ffmpeg, ["-i", src, "-c:v", "libx264", "-preset", "medium", "-crf", "20", out])
        try: os.remove(out)
        except Exception: pass
        return {"fps": r["fps"], "frames": r["frames"], "ok": r["ok"], "err": r["err"]}
    if stage == "ff-x264-4k":
        out = os.path.join(bench_dir(), "out_4k.mp4")
        r = ff_run(ffmpeg, ["-i", src, "-vf", "scale=3840:2160:flags=lanczos", "-c:v", "libx264", "-preset", "fast", "-crf", "22", out])
        try: os.remove(out)
        except Exception: pass
        return {"fps": r["fps"], "frames": r["frames"], "ok": r["ok"], "err": r["err"]}
    if stage == "ff-hw":
        res = {}
        for enc in ff_hw_encoders(ffmpeg):
            if not enc.startswith("h264"):
                continue
            out = os.path.join(bench_dir(), "out_hw.mp4")
            r = ff_run(ffmpeg, ["-i", src, "-c:v", enc, "-b:v", "12M", out], timeout=120)
            try: os.remove(out)
            except Exception: pass
            res[enc] = {"fps": r["fps"], "ok": r["ok"], "err": r["err"]}
        if not res:
            res["_none"] = {"fps": 0, "ok": False, "err": "в этой сборке ffmpeg нет аппаратных кодеров"}
        return res
    raise RuntimeError("unknown ffmpeg stage")


# ───────── запуск набора ─────────
def status():
    j = dict(JOB)
    j.pop("run", None)
    return j


def gpu_submit(data):
    _gpu_result["data"] = data
    _gpu_result["ev"].set()


def cancel():
    _cancel.set()


def start(suites, label="", phase="other", note="", meta=None):
    with _job_lock:
        if JOB.get("state") == "running":
            raise RuntimeError("Бенчмарк уже выполняется")
        _cancel.clear()
        JOB.clear()
        JOB.update({"state": "running", "stage": "init", "log": [], "progress": 0, "startedAt": time.time()})
    threading.Thread(target=_run, args=(suites, label, phase, note, meta), daemon=True).start()


def _log(msg):
    JOB.setdefault("log", []).append(time.strftime("%H:%M:%S ") + msg)


def _run(suites, label, phase, note, meta=None):
    s = core.settings()
    run = {"id": core.new_id("run-"), "ts": core.now_iso(), "label": label, "phase": phase, "note": note, "machineId": core.machine_id(),
           "appVersion": core.version(), "protocol": PROTOCOL, "suites": suites, "results": {}, "stages": {}, "errors": {}, "sensorDump": {}, "engineer": meta}
    stages = [st for su in suites for st in SUITES[su]["stages"]]
    try:
        exe, h = build_exe()
        run["pcbenchBuild"] = h
        _fresh_snapshot()
        env = {"isAdmin": core.is_admin(), "onAC": core.power_status()["onAC"]}
        snap = core.read_json(os.path.join(core.DATA, "latest_snapshot.json")) or {}
        env["powerPlan"] = (snap.get("settings") or {}).get("activePowerPlan")
        env["snapshotId"] = snap.get("id")
        run["env"] = env
        ffmpeg, src = None, None
        if any(x.startswith("ff-") for x in stages):
            ffmpeg = components.ffmpeg_path()
            if not ffmpeg:
                _log("ffmpeg не установлен — тесты монтажа пропущены (Настройки → Компоненты)")
                stages = [x for x in stages if not x.startswith("ff-")]
                run["errors"]["edit"] = "ffmpeg не установлен"
            else:
                _log("Готовлю исходник для монтажных тестов…")
                JOB["stage"] = "prepare"
                src = ff_source(ffmpeg)
                run["ffmpegVersion"] = components.ffmpeg_version()
                if core.IS_WIN:  # запретить Windows троттлить именно ffmpeg
                    core.run(["powercfg", "/powerthrottling", "disable", "/path", ffmpeg], timeout=15)
        total = len(stages)
        for i, st in enumerate(stages):
            if _cancel.is_set():
                raise RuntimeError("cancelled")
            info = STAGE_INFO.get(st, (st, "", "—"))
            JOB.update({"stage": st, "progress": round(100 * i / max(1, total)), "stageLabel": info[0], "stageDesc": info[1].replace("ВСЕ", "ВСЕ (%d)" % (os.cpu_count() or 1)) if st == "cpu-mt" else info[1], "stageTag": info[2],
                        "stageStart": time.time(), "stageIndex": i + 1, "stageTotal": total, "ticks": []})
            _log("▶ " + info[0])
            _cooldown()
            sensors.HUB.record_start()
            t0 = time.time()
            try:
                res = _stage(st, exe, ffmpeg, src, s)
                run["results"][st] = res
            except RuntimeError as e:
                if str(e) == "cancelled":
                    raise
                run["errors"][st] = str(e)
                _log("✖ %s: %s" % (st, e))
            finally:
                if st in ("cpu-mt", "gpu", "ff-x264"):  # полный срез датчиков в «горячем» состоянии — для разбора железа
                    run["sensorDump"][st] = [[x["hw"], x["type"], x["name"], x["value"]] for x in ((sensors.HUB.latest_raw or {}).get("sensors") or [])]
                samples = sensors.HUB.record_stop()
                run["stages"][st] = {"seconds": round(time.time() - t0, 1), "sensors": sensors.stage_summary(samples)}
        JOB.update({"progress": 100, "stage": "done"})
        from . import analyzer
        run["scores"] = analyzer.scores(run)
        run["diagnosis"] = analyzer.diagnose(core.read_json(os.path.join(core.DATA, "latest_snapshot.json")) or {}, run)
        run["findings"] = analyzer.analyze(core.read_json(os.path.join(core.DATA, "latest_snapshot.json")) or {}, run)
        core.write_json(os.path.join(runs_dir(), run["id"] + ".json"), run)
        from . import compare
        compare.ensure_baseline([get_run(r["id"]) for r in list_runs()])   # первый успешный замер фиксируется как эталон и не перезаписывается
        core.add_event("benchmark", "Замер [%s] %s" % (phase, label or run["id"]), runId=run["id"], phase=phase, scores=run["scores"], note=note)
        JOB.update({"state": "done", "runId": run["id"]})
        _log("Готово: " + run["id"])
    except RuntimeError as e:
        if str(e) == "cancelled":
            JOB.update({"state": "cancelled"}); _log("Отменено")
        else:
            JOB.update({"state": "error", "error": str(e)}); _log("Ошибка: " + str(e))
    except Exception as e:
        JOB.update({"state": "error", "error": "%s: %s" % (type(e).__name__, e)}); _log("Ошибка: %s" % e)


def _fresh_snapshot(max_age=600):
    """Перед замером снимок системы не старше 10 минут (питание, процессы, настройки должны соответствовать замеру)."""
    from . import collector
    snap = core.read_json(os.path.join(core.DATA, "latest_snapshot.json")) or {}
    try:
        age = time.time() - time.mktime(time.strptime(snap.get("collectedAt", ""), "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        age = 1e9
    if age > max_age:
        JOB.update({"stage": "snapshot", "stageLabel": STAGE_INFO["snapshot"][0], "stageDesc": STAGE_INFO["snapshot"][1], "stageTag": "—", "stageStart": time.time()})
        _log("Обновляю снимок системы (был устаревшим)…")
        collector.snapshot_and_save("перед замером")


def _cooldown(limit=45, target=72):
    """Перед этапом ждём, пока CPU остынет (иначе тепло прошлого теста искажает следующий). Не дольше limit секунд."""
    t0 = time.time()
    time.sleep(1.5)
    while time.time() - t0 < limit and not _cancel.is_set():
        t = (sensors.HUB.latest or {}).get("cpuTempC")
        if t is None or t <= target:
            return
        JOB.update({"stage": "cooldown", "stageLabel": "Остывание CPU перед этапом (%d°C → %d°C)" % (t, target), "stageDesc": "Пауза, чтобы тепло прошлого теста не искажало следующий (не дольше 45 с)", "stageTag": "—", "stageStart": time.time()})
        time.sleep(2)


def _wait(sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        if _cancel.is_set():
            raise RuntimeError("cancelled")
        time.sleep(0.5)


def _idle(total):
    """Простой: 20 с успокоения, дальше пишем датчики и кто грузит CPU. Запись датчиков перезапускается после успокоения."""
    settle = min(20, max(5, total // 4))
    _wait(settle)
    sensors.HUB.record_start()
    t0 = time.time()
    procs = []
    _wait(max(0, total - settle - 12))
    hold = sensors.HUB.record_stop()   # запись датчиков ставим на паузу: замер процессов сам даёт нагрузку и не должен попасть в данные
    if core.IS_WIN:
        rc, out, err = core.ps_file_utf8(os.path.join(core.ROOT, "scripts", "idle_procs.ps1"), args=["-Seconds", "10"], timeout=60)
        try:
            procs = json.loads(out.strip() or "[]")
            if isinstance(procs, dict):
                procs = [procs]
        except Exception:
            procs = []
    with sensors.HUB.lock:
        sensors.HUB.log = hold
        sensors.HUB.recording = True
    cur = dict(sensors.HUB.latest or {})
    return {"sec": total, "settleSec": settle, "topProcesses": procs, "loadNow": cur.get("cpuLoad")}


def _stage(st, exe, ffmpeg, src, s):
    if st == "cpu-st":
        return run_native(exe, "cpu-st", sec=3)
    if st == "cpu-mt":
        return run_native(exe, "cpu-mt", sec=int(s.get("sustainedSec", 20)))
    if st == "mem":
        return run_native(exe, "mem", mb=128)
    if st == "disk":
        if core.IS_WIN:
            d = s.get("diskTestDir") or (os.path.join(os.environ.get("SystemDrive", "C:") + "\\", "pcset_bench") if core.is_admin() else os.path.join(os.environ.get("TEMP", "C:\\Windows\\Temp"), "pcset_bench"))
        else:
            d = s.get("diskTestDir") or "/tmp/pcset_bench"
        return run_native(exe, "disk", dir=d, mb=int(s.get("diskTestMB", 2048)), randsec=5)
    if st == "latency":
        return run_native(exe, "latency", sec=10)
    if st == "game":
        return run_native(exe, "game", sec=15)
    if st == "idle":
        return _idle(int(s.get("idleSec", 90)))
    if st == "ae-render":
        from . import adobe

        def pcb(x):
            if isinstance(x, str):
                _log(x)
            else:
                JOB.setdefault("ticks", []).append({"ev": "tick", "t": x["elapsed"], "frames": x["frames"]})
                del JOB["ticks"][:-300]
        return adobe.ae_render(pcb, _cancel)
    if st.startswith("ff-"):
        return stage_ffmpeg(st, ffmpeg, src)
    if st == "gpu":
        _gpu_result["ev"].clear(); _gpu_result["data"] = None
        JOB["needsGpu"] = True
        _log("Жду GPU-тест из браузера (держите вкладку приложения открытой и активной)")
        ok = _gpu_result["ev"].wait(timeout=240)
        JOB["needsGpu"] = False
        d = _gpu_result["data"]
        if not ok or not d:
            raise RuntimeError("GPU-тест не выполнен (вкладка браузера была закрыта/неактивна)")
        if d.get("error"):
            raise RuntimeError("GPU-тест: " + str(d["error"]))
        if d.get("hiddenDuring"):
            _log("⚠ вкладка была скрыта во время GPU-теста — результат может быть занижен")
        return d
    raise RuntimeError("неизвестный этап " + st)


def list_runs():
    out = []
    for f in sorted(glob.glob(os.path.join(runs_dir(), "*.json"))):
        r = core.read_json(f)
        if r:
            out.append({k: r.get(k) for k in ("id", "ts", "label", "phase", "note", "scores", "suites", "env", "protocol", "appVersion", "errors")})
    return out


def get_run(rid):
    if not re.match(r"^[\w-]+$", rid):
        return None
    return core.read_json(os.path.join(runs_dir(), rid + ".json"))
