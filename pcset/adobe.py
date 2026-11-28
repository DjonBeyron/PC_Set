"""Adobe-тесты: After Effects (автоматически через AfterFX + aerender) и Premiere Pro (с проводником: панель ведёт, сама засекает время по файлу).

ВАЖНО: на Linux (где писался код) After Effects нет, поэтому реальный запуск проверяется только на вашем ПК; все шаги и ошибки пишутся в журнал.
"""
import glob, json, os, re, shutil, subprocess, threading, time
from . import core, sensors

AE_DEFAULTS = {"width": 2560, "height": 1440, "fps": 30, "duration": 6, "frames": 60, "layers": 12}


def adobe_dir(*p):
    return core.ensure("adobe", *p)


# ───────── поиск установленных программ ─────────
def find_ae():
    s = core.settings()
    cands = []
    custom = (s.get("aePath") or "").strip().strip('"')
    if custom:
        if os.path.isdir(custom):
            cands.append(custom)
        else:
            cands.append(os.path.dirname(custom))
    if core.IS_WIN:
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files"):
            cands += sorted(glob.glob(os.path.join(base, "Adobe", "Adobe After Effects*", "Support Files")), reverse=True)
    for d in cands:
        for nm in ("aerender.exe", "aerender"):
            p = os.path.join(d, nm)
            if os.path.exists(p):
                afx = next((os.path.join(d, x) for x in ("AfterFX.com", "AfterFX.exe", "AfterFX") if os.path.exists(os.path.join(d, x))), None)
                ver = re.search(r"After Effects ([\w .]+?)[\\/]", d + "/")
                return {"aerender": p, "afterfx": afx, "dir": d, "version": ver.group(1) if ver else ""}
    return None


def find_premiere():
    if not core.IS_WIN:
        return None
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files"):
        for d in sorted(glob.glob(os.path.join(base, "Adobe", "Adobe Premiere Pro*")), reverse=True):
            exe = os.path.join(d, "Adobe Premiere Pro.exe")
            if os.path.exists(exe):
                return {"exe": exe, "dir": d, "version": os.path.basename(d).replace("Adobe Premiere Pro", "").strip()}
    return None


def info():
    ae, pr = find_ae(), find_premiere()
    return {"ae": ({"version": ae["version"], "aerender": ae["aerender"], "canBuild": bool(ae["afterfx"])} if ae else None),
            "premiere": ({"version": pr["version"], "exe": pr["exe"]} if pr else None)}


# ───────── After Effects: сцена и рендер ─────────
JSX = r'''// PC SET: сборка тяжёлой сцены After Effects для замера времени рендера (сгенерировано приложением)
(function () {
  var P = %PARAMS%;
  var lf = new File(P.logPath); lf.encoding = "UTF-8"; lf.open("w");
  function log(s) { try { lf.writeln(s); } catch (e) {} }
  function trySet(prop, v) { try { prop.setValue(v); return true; } catch (e) { return false; } }
  function byName(eff, names, v) {
    var i, n, p, k;
    for (i = 1; i <= eff.numProperties; i++) {
      p = eff.property(i); if (!p) continue; n = (p.name || "").toLowerCase();
      for (k = 0; k < names.length; k++) { if (n.indexOf(names[k]) >= 0) { return trySet(p, v); } }
    }
    return false;
  }
  try {
    log("AE " + app.version);
    var proj = app.newProject();
    var comp = proj.items.addComp("PCSET_Bench", P.width, P.height, 1.0, P.duration, P.fps);
    try { comp.motionBlur = true; comp.shutterAngle = 180; comp.shutterPhase = -90; comp.motionBlurSamples = 16; } catch (e) { log("motion blur: " + e); }
    comp.layers.addSolid([0.04, 0.05, 0.09], "bg", P.width, P.height, 1.0);
    var i;
    for (i = 0; i < P.layers; i++) {
      var col = [((i * 37) % 255) / 255, ((i * 91) % 255) / 255, ((i * 53) % 255) / 255];
      var L = comp.layers.addSolid(col, "noise" + i, P.width, P.height, 1.0);
      try { L.motionBlur = true; } catch (e) {}
      try { L.blendingMode = (i % 2 == 0) ? BlendingMode.OVERLAY : BlendingMode.ADD; } catch (e) {}
      var fx = L.property("ADBE Effect Parade");
      try {
        var fn = fx.addProperty("ADBE Fractal Noise");
        byName(fn, ["complexity", "сложность"], 9);
        var evo = null, j; for (j = 1; j <= fn.numProperties; j++) { var q = fn.property(j); var nm = (q.name || "").toLowerCase(); if (nm.indexOf("evolution") >= 0 || nm.indexOf("эволюц") >= 0) { evo = q; } }
        if (evo) { try { evo.expression = "time*180+" + (i * 40); } catch (e) {} }
      } catch (e) { log("fractal noise: " + e); }
      try { var gb = fx.addProperty("ADBE Gaussian Blur 2"); trySet(gb.property(1), 30 + i); } catch (e) { log("blur: " + e); }
      try { var td = fx.addProperty("ADBE Turbulent Displace"); trySet(td.property(2), 120); } catch (e) { log("turbulent: " + e); }
      try { fx.addProperty("ADBE Glo2"); } catch (e) { log("glow: " + e); }
      try { L.property("ADBE Transform Group").property("ADBE Position").expression = "wiggle(2, 300)"; } catch (e) { log("wiggle: " + e); }
    }
    var item = proj.renderQueue.items.add(comp);
    try { item.timeSpanStart = 0; item.timeSpanDuration = P.frames / P.fps; } catch (e) { log("timespan: " + e); }
    var om = item.outputModule(1);
    var okT = false, tn = ["PNG Sequence", "Lossless", "TIFF Sequence"], t;
    for (t = 0; t < tn.length && !okT; t++) { try { om.applyTemplate(tn[t]); okT = true; log("шаблон вывода: " + tn[t]); } catch (e) { } }
    try { om.file = new File(P.outPath); } catch (e) { log("output file: " + e); }
    proj.save(new File(P.aepPath));
    log("OK");
  } catch (e) { log("ОШИБКА: " + e); }
  try { lf.close(); } catch (e) {}
  try { app.project.close(CloseOptions.DO_NOT_SAVE_CHANGES); } catch (e) {}
  try { app.quit(); } catch (e) {}
})();
'''


def _params(extra=None):
    p = dict(AE_DEFAULTS)
    p.update(core.settings().get("aeParams") or {})
    p.update(extra or {})
    return p


def build_ae_project(ae, params, log_cb=None):
    """Собрать проект через AfterFX -r script.jsx. Возвращает (путь к .aep, журнал сборки). Кэшируется по параметрам."""
    d = adobe_dir()
    key = re.sub(r"\W+", "_", json.dumps(params, sort_keys=True))[:60]
    aep = os.path.join(d, "ae_bench_%s.aep" % key)
    if os.path.exists(aep) and os.path.getsize(aep) > 1000:
        return aep, "проект найден в кэше"
    if not ae.get("afterfx"):
        raise RuntimeError("не найден AfterFX.com/AfterFX.exe — нельзя собрать тестовый проект (укажите папку Support Files в Настройках)")
    logp = os.path.join(d, "ae_build.log")
    if os.path.exists(logp):
        os.remove(logp)
    out_dir = os.path.join(d, "out")
    os.makedirs(out_dir, exist_ok=True)
    pj = dict(params, aepPath=aep.replace("\\", "/"), logPath=logp.replace("\\", "/"), outPath=os.path.join(out_dir, "bench_[#####].png").replace("\\", "/"))
    jsx = os.path.join(d, "pcset_build_ae.jsx")
    with open(jsx, "w", encoding="utf-8") as f:
        f.write(JSX.replace("%PARAMS%", json.dumps(pj)))
    if log_cb:
        log_cb("Собираю тестовую сцену в After Effects (окно AE может появиться и закрыться, не трогайте его)…")
    p = subprocess.Popen([ae["afterfx"], "-r", jsx], creationflags=core.popen_flags(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    while time.time() - t0 < 240:
        if os.path.exists(logp):
            txt = open(logp, encoding="utf-8", errors="replace").read()
            if "OK" in txt.split("\n")[-3:] or "ОШИБКА" in txt or txt.strip().endswith("OK"):
                break
        if p.poll() is not None and time.time() - t0 > 5:
            break
        time.sleep(1)
    try:
        p.wait(timeout=20)
    except Exception:
        p.kill()
    txt = open(logp, encoding="utf-8", errors="replace").read() if os.path.exists(logp) else "(журнал сборки не создан — AfterFX не выполнил скрипт)"
    if not os.path.exists(aep):
        raise RuntimeError("проект не создан. Журнал AE: " + txt[-400:])
    return aep, txt[-500:]


def ae_render(progress_cb=None, cancel=None):
    ae = find_ae()
    if not ae:
        raise RuntimeError("After Effects не найден (укажите путь в Настройки → Adobe)")
    params = _params()
    aep, build_log = build_ae_project(ae, params, progress_cb)
    out_dir = os.path.join(adobe_dir(), "out")
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    cmd = [ae["aerender"], "-project", aep, "-sound", "OFF", "-v", "ERRORS_AND_PROGRESS"]
    t0 = time.time()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=core.popen_flags())
    tail, frames = [], 0
    for raw in p.stdout:
        line = raw.decode("utf-8", "replace").rstrip()
        tail.append(line)
        del tail[:-40]
        m = re.search(r"PROGRESS:.*\((\d+)\):", line)
        if m:
            frames = max(frames, int(m.group(1)))
            if progress_cb:
                progress_cb({"frames": frames, "elapsed": round(time.time() - t0, 1)})
        if cancel and cancel.is_set():
            p.kill()
            raise RuntimeError("cancelled")
        if time.time() - t0 > 1800:
            p.kill()
            raise RuntimeError("рендер превысил 30 минут — уменьшите сцену (aeParams)")
    p.wait()
    sec = time.time() - t0
    shutil.rmtree(out_dir, ignore_errors=True)
    ok = p.returncode == 0 and frames > 0 or (p.returncode == 0 and any("Finished composition" in x for x in tail))
    total_frames = params["frames"]
    res = {"ok": bool(ok), "seconds": round(sec, 1), "frames": total_frames, "fps": round(total_frames / sec, 2) if sec > 0 else 0, "params": params, "aeVersion": ae.get("version"),
           "returnCode": p.returncode, "tail": tail[-8:], "buildLog": build_log[-200:]}
    if not ok:
        raise RuntimeError("aerender завершился с кодом %s: %s" % (p.returncode, " | ".join(tail[-4:])))
    if sec < 20:
        res["note"] = "Сцена отрендерилась быстрее 20 с — для более точного замера увеличьте aeParams.frames/layers"
    return res


# ───────── Premiere: исходник и оценка «здоровья» рендера ─────────
def premiere_source(ffmpeg):
    d = adobe_dir()
    path = os.path.join(d, "PCSET_premiere_source_4k.mp4")
    if os.path.exists(path) and os.path.getsize(path) > 5_000_000:
        return path
    from . import bench
    r = bench.ff_run(ffmpeg, ["-f", "lavfi", "-i", "testsrc2=size=3840x2160:rate=30,noise=alls=10:allf=t:all_seed=7,format=yuv420p", "-t", "20", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", path], timeout=600)
    if not r["ok"]:
        raise RuntimeError("не удалось создать тестовое видео: " + r["err"])
    return path


def render_health(summary):
    """Короткий вывод по датчикам во время рендера: что ограничивало и достаточно ли загружен CPU."""
    a = (summary or {}).get("agg") or {}
    g = lambda k, f: (a.get(k) or {}).get(f)
    facts, verdict = [], []
    load, tmax, pf, pl, cf, cl = g("cpuLoad", "avg"), g("cpuTempC", "max"), g("cpuPowerW", "first"), g("cpuPowerW", "last"), g("cpuClockMHz", "first"), g("cpuClockMHz", "last")
    ml, ma = g("memLoadPct", "max"), g("memAvailGB", "min")
    if ml is not None:
        facts.append("память занята до %.0f%% (свободно минимум %.1f ГБ)" % (ml, ma if ma is not None else 0))
    if load is not None:
        facts.append("загрузка CPU в среднем %.0f%%" % load)
        if load < 60 and ml is not None and ml >= 90:
            verdict.append("оперативная память исчерпана (%.0f%%), а процессор загружен только на %.0f%% — рендер упёрся в ПАМЯТЬ" % (ml, load))
        elif load < 60:
            verdict.append("процессор загружен слабо (%.0f%%) — узкое место не в процессоре (диск, одно-поточные этапы или GPU-эффекты)" % load)
    if tmax is not None:
        facts.append("макс. температура %.0f °C" % tmax)
    if pf and pl and pf > 0 and (pf - pl) / pf > 0.15:
        verdict.append("мощность CPU упала с %.0f до %.0f Вт за время рендера — лимит мощности/нагрев" % (pf, pl))
    if cf and cl and cf > 0 and (cf - cl) / cf > 0.12:
        verdict.append("частота ядер упала с %.0f до %.0f МГц — троттлинг" % (cf, cl))
    if tmax is not None and tmax >= 95:
        verdict.append("температура упёрлась в %.0f °C" % tmax)
    return {"facts": facts, "verdict": verdict or ["явных признаков троттлинга за время рендера нет"]}
