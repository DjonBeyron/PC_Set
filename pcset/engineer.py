"""Режим инженера: автоматический прогон сценариев по плейбуку, подготовленному под конкретный ПК.

Для каждого сценария: применить настройки -> ПРОВЕРИТЬ, что система их приняла -> дождаться, пока ПК остынет и затихнет ->
замер -> откатить -> проверить откат. В конце: сравнительная таблица, выбор лучшего пресета, его применение и подтверждающий замер.
Всё, что нельзя сделать программно, явно перечисляется в разделе «Ручные действия» итогов.
"""
import json, math, os, threading, time, traceback
from . import core, fixes, bench, sensors, compare, collector

JOB = {"state": "idle"}          # idle | running | waiting_manual | done | error | cancelled
_cancel = threading.Event()
_cont = threading.Event()
_lock = threading.Lock()


# ───────── плейбук ─────────
def playbook_candidates():
    d = os.path.join(core.ROOT, "engineer")
    return [os.path.join(d, core.machine_slug() + ".json"), os.path.join(d, "default.json")]


def load_playbook(path=None):
    for p in ([path] if path else playbook_candidates()):
        if p and os.path.exists(p):
            pb = core.read_json(p)
            if pb:
                pb["_path"] = p
                return pb
    return None


def public_playbook(pb):
    if not pb:
        return None
    tw = {f["id"]: f for f in fixes.list_fixes()}
    scen = []
    for sc in pb.get("scenarios", []):
        scen.append({"id": sc["id"], "title": sc["title"], "manual": bool(sc.get("manual")), "tweaks": [{"id": t, "title": (tw.get(t) or {}).get("title", t), "exists": t in tw} for t in sc.get("tweaks", [])]})
    return {"id": pb.get("id"), "title": pb.get("title"), "note": pb.get("note"), "scenarios": scen, "preconditions": pb.get("preconditions", []),
            "base": [{"id": t, "title": (tw.get(t) or {}).get("title", t)} for t in pb.get("base", [])], "profile": pb.get("profile", {}), "estimateMin": estimate_min(pb), "path": os.path.basename(pb["_path"])}


def estimate_min(pb):
    prof = pb.get("profile", {})
    per = 2.5 + prof.get("sustainedSec", 40) / 60.0 + prof.get("idleSec", 60) / 60.0 + pb.get("settle", {}).get("maxWaitSec", 300) / 60.0 * 0.4
    n = len(pb.get("scenarios", [])) + (1 if pb.get("confirm", True) else 0)
    return int(round(n * per))


# ───────── служебное ─────────
def eng_dir():
    return core.ensure("engineer")


def active_path():
    return os.path.join(eng_dir(), "active.json")


def active_list():
    return core.read_json(active_path(), []) or []


def _active_set(lst):
    core.write_json(active_path(), lst)


def log(msg):
    JOB.setdefault("log", []).append(time.strftime("%H:%M:%S ") + msg)
    del JOB["log"][:-300]
    core.log("engineer: " + msg)


def status():
    j = dict(JOB)
    j.pop("report", None)
    return j


def _check_cancel():
    if _cancel.is_set():
        raise RuntimeError("cancelled")


def cancel():
    _cancel.set()
    _cont.set()


def dismiss():
    if JOB.get("state") in ("done", "error", "cancelled"):
        JOB.clear()
        JOB["state"] = "idle"
    return {"ok": True}


def continue_manual():
    _cont.set()


# ───────── настройки: применить/проверить/откатить с логом состояния ─────────
def _state_of(fid):
    """ВКЛ/ВЫКЛ по факту: прогон verify в режиме «применено»."""
    try:
        r = fixes.verify(fid, "apply")
        return "ВКЛ" if r["ok"] else "ВЫКЛ", r["output"]
    except Exception as e:
        return "н/д", str(e)


def tweak_apply(fid, scenario, slog, snapshots=False):
    title = (fixes.get_fix(fid) or {}).get("title", fid)
    before, _ = _state_of(fid)
    JOB["step"] = "Применяю: " + title
    log("▶ применяю «%s» (сценарий %s), состояние до: %s" % (title, scenario, before))
    if before == "ВКЛ":   # уже включено до режима инженера: не трогаем и не откатываем (иначе откат вернёт не то состояние)
        slog.append({"scenario": scenario, "tweak": fid, "title": title, "action": "apply", "before": before, "after": "ВКЛ", "scriptOk": True, "verified": True, "preexisting": True,
                     "detail": "уже было включено до режима инженера — оставлено как есть"})
        log("ℹ «%s» уже включено — пропускаю (останется после запуска)" % title)
        return True
    try:
        e = fixes.apply(fid, restore_point=False, snapshots=snapshots)
    except Exception as ex:
        slog.append({"scenario": scenario, "tweak": fid, "title": title, "action": "apply", "before": before, "after": "н/д", "scriptOk": False, "verified": False, "detail": str(ex)})
        log("✖ %s: %s" % (title, ex))
        return False
    after, det = _state_of(fid)
    ok = e.get("status") == "applied" and e.get("verified") is not False and after == "ВКЛ"
    slog.append({"scenario": scenario, "tweak": fid, "title": title, "action": "apply", "before": before, "after": after, "scriptOk": e.get("status") == "applied", "verified": ok,
                 "detail": (det or "").replace("\n", " | ")[:300], "stdout": (e.get("stdout") or "")[-300:], "reboot": bool((fixes.get_fix(fid) or {}).get("reboot"))})
    if ok:
        act = [a for a in active_list() if a["id"] != fid] + [{"id": fid, "scenario": scenario, "ts": core.now_iso()}]
        _active_set(act)
    log("%s %s: состояние после — %s (система %s)" % ("✔" if ok else "✖", title, after, "подтвердила" if ok else "НЕ подтвердила"))
    return ok


def tweak_undo(fid, scenario, slog, snapshots=False):
    title = (fixes.get_fix(fid) or {}).get("title", fid)
    before, _ = _state_of(fid)
    JOB["step"] = "Откатываю: " + title
    log("↶ откатываю «%s», состояние до: %s" % (title, before))
    try:
        e = fixes.undo(fid, snapshots=snapshots)
    except Exception as ex:
        slog.append({"scenario": scenario, "tweak": fid, "title": title, "action": "undo", "before": before, "after": "н/д", "scriptOk": False, "verified": False, "detail": str(ex)})
        log("✖ откат %s: %s" % (title, ex))
        return False
    after, det = _state_of(fid)
    ok = e.get("status") == "reverted" and e.get("verified") is not False and after == "ВЫКЛ"
    vstep = next((s_["detail"] for s_ in (e.get("steps") or []) if "проверка" in s_["name"]), None)   # результат проверки именно ОТКАТА
    slog.append({"scenario": scenario, "tweak": fid, "title": title, "action": "undo", "before": before, "after": after, "scriptOk": e.get("status") == "reverted", "verified": ok,
                 "detail": (vstep or det or "").replace("\n", " | ")[:300]})
    if ok:
        _active_set([a for a in active_list() if a["id"] != fid])
    log("%s откат %s: состояние после — %s" % ("✔" if ok else "✖", title, after))
    return ok


def revert_all():
    """Вернуть всё, что режим инженера применил (в обратном порядке). Работает и после аварийного закрытия приложения."""
    slog, res = [], []
    for a in reversed(active_list()):
        ok = tweak_undo(a["id"], "возврат", slog)
        res.append({"id": a["id"], "ok": ok})
    return {"results": res, "log": slog, "left": active_list()}


# ───────── ожидание «объективных условий» ─────────
def wait_settle(cfg, label):
    t0 = time.time()
    stable = 0
    last = {}
    while time.time() - t0 < cfg.get("maxWaitSec", 300):
        _check_cancel()
        h = sensors.HUB.latest or {}
        temp, load = h.get("cpuTempC"), h.get("cpuLoad")
        ok = (load is None or load <= cfg.get("loadPct", 8)) and (temp is None or temp <= cfg.get("tempC", 68))
        stable = stable + 1 if ok else 0
        last = {"temp": temp, "load": load}
        JOB["wait"] = {"label": label, "temp": temp, "load": load, "target": cfg.get("tempC", 68), "loadMax": cfg.get("loadPct", 8), "stable": stable, "need": cfg.get("stableSec", 15), "elapsed": int(time.time() - t0)}
        JOB["step"] = "Жду, пока ПК остынет и затихнет (%s °C → ≤%s °C)" % (temp if temp is not None else "—", cfg.get("tempC", 68))
        if stable >= cfg.get("stableSec", 15):
            JOB["wait"] = None
            return {"ok": True, "waitedSec": int(time.time() - t0), **last}
        time.sleep(1)
    JOB["wait"] = None
    log("⚠ %s: ПК не успел остыть/затихнуть за %d с (температура %s °C, загрузка %s%%) — замер может быть занижен" % (label, cfg.get("maxWaitSec", 300), last.get("temp"), last.get("load")))
    return {"ok": False, "waitedSec": int(time.time() - t0), "timeout": True, **last}


# ───────── замер ─────────
def run_bench(prof, label, note, meta):
    s = core.settings()
    saved = {k: s.get(k) for k in ("sustainedSec", "diskTestMB", "idleSec")}
    core.save_settings({"sustainedSec": prof.get("sustainedSec", 40), "diskTestMB": prof.get("diskMB", 512), "idleSec": prof.get("idleSec", 60)})
    try:
        bench.start(prof.get("suites", ["idle", "cpu", "edit", "gamecpu"]), label, "engineer", note, meta)
        time.sleep(1)
        while bench.JOB.get("state") == "running":
            if _cancel.is_set():
                bench.cancel()
            JOB["step"] = "Замер: " + str(bench.JOB.get("stageLabel") or bench.JOB.get("stage") or "…")
            JOB["bench"] = {"stage": bench.JOB.get("stageLabel"), "progress": bench.JOB.get("progress")}
            time.sleep(1)
        _check_cancel()
        if bench.JOB.get("state") != "done":
            raise RuntimeError("замер не завершён: %s" % (bench.JOB.get("error") or bench.JOB.get("state")))
        return bench.JOB.get("runId")
    finally:
        core.save_settings(saved)
        JOB["bench"] = None


# ───────── оценка ─────────
def perf_ratio(flat, base, metrics):
    ls = []
    for m in metrics:
        a, b = flat.get(m), base.get(m)
        if a and b and a > 0 and b > 0:
            ls.append(math.log(a / b))
    return round((math.exp(sum(ls) / len(ls)) - 1) * 100, 1) if ls else None


def build_table(scens, pb):
    metrics = [("cpu_st", "CPU: один поток", "очки", True), ("cpu_mt", "CPU: все потоки", "очки", True), ("cpu_mt_tail", "CPU: устойчивая нагрузка (конец)", "очки", True),
               ("cpu_mt_drop", "CPU: просадка за минуту", "%", False), ("ff_effects", "Монтаж: эффекты", "fps", True), ("ff_x264", "Монтаж: экспорт 1080p", "fps", True),
               ("ff_x264_4k", "Монтаж: экспорт 4K", "fps", True), ("gm_fps", "Игры: симуляция кадра", "fps", True), ("idle_temp", "Простой: температура CPU", "°C", False),
               ("idle_power", "Простой: мощность CPU", "Вт", False), ("idle_clock", "Простой: частота", "МГц", False), ("cpu_temp_max", "Под нагрузкой: макс. температура", "°C", False),
               ("cpu_power_mt", "Под нагрузкой: мощность CPU", "Вт", True), ("cpu_clock_mt", "Под нагрузкой: частота ядер", "МГц", True)]
    rows = []
    for key, label, unit, hib in metrics:
        vals = [(s.get("flat") or {}).get(key) for s in scens]
        if not any(v is not None for v in vals):
            continue
        present = [v for v in vals if v is not None]
        best = (max(present) if hib else min(present)) if present else None
        rows.append({"key": key, "label": label, "unit": unit, "higherIsBetter": hib, "values": vals, "best": best})
    return rows


def score_and_pick(scens, pb):
    sc = pb.get("score", {})
    pm = sc.get("perf", ["cpu_mt", "cpu_mt_tail", "ff_x264", "ff_x264_4k", "ff_effects"])
    min_gain = sc.get("minGainPct", 3)
    idle_max = sc.get("idleTempMaxIncreaseC", 8)
    ok_runs = [s for s in scens if s.get("flat")]
    if not ok_runs:
        return None
    base = ok_runs[0]
    for s in scens:
        if not s.get("flat"):
            s["gainPct"] = None
            continue
        s["gainPct"] = 0.0 if s is base else perf_ratio(s["flat"], base["flat"], pm)
        it, bt = s["flat"].get("idle_temp"), base["flat"].get("idle_temp")
        s["idleDeltaC"] = round(it - bt, 1) if (it is not None and bt is not None) else None
        s["disqualified"] = None
        if s is not base and s["idleDeltaC"] is not None and s["idleDeltaC"] > idle_max:
            s["disqualified"] = "в простое горячее базового на %.0f °C" % s["idleDeltaC"]
        if s.get("settle") and not s["settle"].get("ok") and s is not base:
            s.setdefault("notes", []).append("перед замером ПК не успел успокоиться — результат менее надёжен")
    cands = [s for s in ok_runs if s is not base and s.get("gainPct") is not None and s["gainPct"] >= min_gain and not s.get("disqualified") and s.get("status") == "ok"]
    best = max(cands, key=lambda s: s["gainPct"]) if cands else base
    return {"scenarioId": best["id"], "title": best["title"], "gainPct": best.get("gainPct") or 0.0, "isBase": best is base, "baseId": base["id"], "minGainPct": min_gain,
            "reason": ("лучший по устойчивой скорости: %+.1f%% к исходному" % best["gainPct"]) if best is not base else
                      "ни один сценарий не дал выигрыша ≥ %s%% без побочных эффектов — лучше ничего не менять" % min_gain}


def manual_actions(pb, scens, report):
    acts = []
    for m in pb.get("manualActions", []):
        acts.append({"title": m["title"], "why": m.get("why", ""), "who": "вы", "static": True})
    temps = [t for t in (((s.get("flat") or {}).get("cpu_temp_max")) for s in scens if s.get("flat")) if t is not None]
    if temps and min(temps) >= 93:
        acts.append({"title": "Почистить систему охлаждения / проверить термопасту / поставить ноутбук на подставку", "why": "Во ВСЕХ сценариях процессор упирался в %.0f °C — программными настройками это не исправить." % max(temps), "who": "вы"})
    if any(a.get("reboot") for a in report.get("settingsLog", []) if a.get("verified") and a["action"] == "apply"):
        acts.append({"title": "Перезагрузить ПК", "why": "Часть применённых настроек (например, отключение Power Throttling) вступает в силу только после перезагрузки.", "who": "вы"})
    for a in report.get("settingsLog", []):
        if a["action"] == "apply" and not a.get("verified"):
            tn = pb.get("tweakNotes", {}).get(a["tweak"])
            acts.append({"title": "Настройка «%s» не применилась автоматически" % a["title"], "why": (tn or "Система не подтвердила изменение (см. журнал настроек).") + " Подробности: " + (a.get("detail") or "")[:160], "who": "вы или Claude (пришлите логи)"})
    to = [s for s in scens if s.get("settle") and not s["settle"].get("ok")]
    if len(to) >= max(2, len(scens) // 2):
        acts.append({"title": "Повторить запуск в более спокойных условиях", "why": "В %d из %d сценариев ПК не успевал остыть/затихнуть перед замером — закройте программы, проверьте фоновые процессы в разделе «Простой»." % (len(to), len(scens)), "who": "вы"})
    ms = [s for s in scens if s.get("manual") and s.get("status") == "ok"]
    rec = report.get("recommended") or {}
    for s in ms:
        if rec.get("scenarioId") == s["id"]:
            acts.append({"title": "Включить настройку сценария «%s»" % s["title"], "why": "Он дал лучший результат, но приложение не может переключить его само. " + (s.get("manual", {}).get("prompt") or ""), "who": "вы"})
    seen, out = set(), []
    for a in acts:
        if a["title"] not in seen:
            seen.add(a["title"])
            out.append(a)
    return out


# ───────── главный сценарий ─────────
def start(confirmed=None, playbook_path=None):
    with _lock:
        if JOB.get("state") in ("running", "waiting_manual"):
            raise RuntimeError("Режим инженера уже выполняется")
        pb = load_playbook(playbook_path)
        if not pb:
            raise RuntimeError("Нет плейбука для этого ПК (engineer/%s.json или engineer/default.json)" % core.machine_slug())
        _cancel.clear()
        _cont.clear()
        JOB.clear()
        JOB.update({"state": "running", "startedAt": time.time(), "log": [], "step": "Подготовка", "playbookTitle": pb.get("title"), "scenarioIndex": 0,
                    "scenarioTotal": len(pb.get("scenarios", [])) + (1 if pb.get("confirm", True) else 0), "wait": None, "bench": None})
    threading.Thread(target=_run, args=(pb, confirmed or [], playbook_path), daemon=True).start()


def _run(pb, confirmed, playbook_path):
    eid = core.new_id("eng-")
    slog = []
    scens = []
    report = {"id": eid, "ts": core.now_iso(), "playbook": {"id": pb.get("id"), "title": pb.get("title"), "file": os.path.basename(pb["_path"])}, "machine": core.machine_slug(),
              "appVersion": core.version(), "conditions": {"confirmedManual": confirmed, "ac": core.power_status().get("onAC"), "admin": core.is_admin()}, "scenarios": [], "settingsLog": slog, "problems": []}
    JOB["reportId"] = eid
    try:
        # --- предусловия
        if not core.is_admin() and core.IS_WIN:
            raise RuntimeError("Нужны права администратора: нажмите «Запустить от администратора»")
        pcs = core.power_status()
        snap0 = collector.latest() or {}
        if (snap0.get("system") or {}).get("isLaptop") and pcs.get("onAC") is False:
            raise RuntimeError("Ноутбук работает от батареи — подключите зарядку и запустите снова")
        log("Режим инженера: плейбук «%s», сценариев: %d" % (pb.get("title"), len(pb.get("scenarios", []))))
        JOB["step"] = "Снимок системы"
        snap = collector.snapshot_and_save("режим инженера: до") if core.IS_WIN or not collector.latest() else collector.latest()
        report["conditions"]["snapshotId"] = (snap or {}).get("id")
        report["conditions"]["activePlanBefore"] = ((snap or {}).get("settings") or {}).get("activePowerPlan")
        settle = pb.get("settle", {})
        prof = pb.get("profile", {})
        # --- базовые настройки (общая чистая точка отсчёта)
        for fid in pb.get("base", []):
            _check_cancel()
            if not tweak_apply(fid, "база", slog):
                report["problems"].append("Базовая настройка «%s» не применилась — результаты сценариев могут быть неточны" % ((fixes.get_fix(fid) or {}).get("title", fid)))
        # --- сценарии
        total = len(pb.get("scenarios", []))
        for i, sc in enumerate(pb.get("scenarios", []), 1):
            _check_cancel()
            JOB.update({"scenarioIndex": i, "scenarioTitle": sc["title"]})
            S = {"id": sc["id"], "title": sc["title"], "manual": sc.get("manual"), "tweaks": sc.get("tweaks", []), "status": "ok", "notes": []}
            scens.append(S)
            log("━━ Сценарий %d из %d: %s" % (i, total, sc["title"]))
            applied = []
            try:
                if sc.get("manual"):
                    JOB.update({"state": "waiting_manual", "manualPrompt": sc["manual"].get("prompt"), "manualTitle": sc["title"]})
                    _cont.clear()
                    log("⏸ жду вас: " + (sc["manual"].get("prompt") or ""))
                    while not _cont.is_set():
                        _check_cancel()
                        time.sleep(0.5)
                    JOB.update({"state": "running", "manualPrompt": None})
                    S["manualConfirmedAt"] = core.now_iso()
                allok = True
                for fid in sc.get("tweaks", []):
                    ok = tweak_apply(fid, sc["id"], slog)
                    if ok and not slog[-1].get("preexisting"):
                        applied.append(fid)
                    allok = allok and ok
                if not allok:
                    S["status"] = "tweak-failed"
                    S["notes"].append("настройка не применилась — замер этого сценария пропущен")
                    report["problems"].append("Сценарий «%s»: настройка не применилась/не подтверждена системой — замер пропущен" % sc["title"])
                else:
                    S["settle"] = wait_settle(settle, sc["title"])
                    rid = run_bench(prof, "инженер: " + sc["title"], sc["title"], {"engineerId": eid, "scenario": sc["id"]})
                    S["runId"] = rid
                    run = bench.get_run(rid) or {}
                    S["flat"] = compare.flatten(run)
                    S["errors"] = run.get("errors") or {}
                    ia = (((run.get("stages") or {}).get("idle") or {}).get("sensors") or {}).get("agg") or {}
                    S["idle"] = {k: (ia.get(k) or {}).get("avg") for k in ("cpuTempC", "cpuPowerW", "cpuClockMHz", "cpuLoad")}
                    S["idleTop"] = ((run.get("results") or {}).get("idle") or {}).get("topProcesses", [])[:5]
                    log("✔ замер сценария готов: %s" % rid)
            finally:
                for fid in reversed(applied):
                    if not tweak_undo(fid, sc["id"], slog):
                        report["problems"].append("Откат «%s» после сценария «%s» не подтверждён системой" % ((fixes.get_fix(fid) or {}).get("title", fid), sc["title"]))
                if sc.get("manual") and sc["manual"].get("restore") and not _cancel.is_set():
                    JOB.update({"state": "waiting_manual", "manualPrompt": sc["manual"]["restore"], "manualTitle": "Верните прежний режим"})
                    _cont.clear()
                    log("⏸ жду вас: " + sc["manual"]["restore"])
                    while not _cont.is_set() and not _cancel.is_set():
                        time.sleep(0.5)
                    JOB.update({"state": "running", "manualPrompt": None})
        report["scenarios"] = scens
        # --- выбор лучшего и подтверждающий замер
        JOB["step"] = "Сравнение сценариев"
        rec = score_and_pick(scens, pb)
        report["recommended"] = rec
        report["table"] = build_table(scens, pb)
        final = {"applied": [], "verified": None, "confirm": None}
        if rec and not rec["isBase"]:
            best = next(s for s in scens if s["id"] == rec["scenarioId"])
            if best.get("manual"):
                final["note"] = "рекомендованный сценарий ручной — применить программно нельзя"
            else:
                JOB.update({"scenarioIndex": total + 1, "scenarioTitle": "Подтверждение: " + best["title"]})
                ok = True
                for fid in best["tweaks"]:
                    ok = tweak_apply(fid, "итог", slog) and ok
                final["applied"] = best["tweaks"]
                final["verified"] = ok
                if ok and pb.get("confirm", True):
                    wait = wait_settle(settle, "подтверждающий замер")
                    rid = run_bench(prof, "инженер: подтверждение", "подтверждение: " + best["title"], {"engineerId": eid, "scenario": best["id"], "confirm": True})
                    flat = compare.flatten(bench.get_run(rid) or {})
                    base = next(s for s in scens if s.get("flat"))
                    pm = pb.get("score", {}).get("perf", ["cpu_mt", "cpu_mt_tail", "ff_x264", "ff_x264_4k", "ff_effects"])
                    g2 = perf_ratio(flat, base["flat"], pm)
                    final["confirm"] = {"runId": rid, "gainPct": g2, "scenarioGainPct": best.get("gainPct"), "settle": wait}
                    rec["confirmedGainPct"] = g2
                    if g2 is None or g2 < rec["minGainPct"] / 2:
                        log("✖ повторный замер НЕ подтвердил выигрыш (%s%%) — откатываю пресет" % g2)
                        for fid in reversed(best["tweaks"]):
                            tweak_undo(fid, "итог", slog)
                        final["applied"] = []
                        final["reverted"] = True
                        report["recommended"] = {**rec, "isBase": True, "reason": "выигрыш не подтвердился повторным замером (%s%%) — оставлены стандартные настройки" % g2, "scenarioId": rec["baseId"], "title": "Исходный (стандартные настройки)"}
                    else:
                        rec["reason"] += "; повторный замер подтвердил: %+.1f%%" % g2
                elif not ok:
                    report["problems"].append("Рекомендованный пресет не удалось применить полностью")
        report["final"] = final
        report["manualActions"] = manual_actions(pb, scens, report)
        report["activeTweaks"] = [a["id"] for a in active_list()]
        JOB.update({"state": "done", "step": "Готово"})
        log("Готово. Рекомендация: %s" % ((report.get("recommended") or {}).get("title")))
    except RuntimeError as e:
        report["scenarios"] = scens
        if str(e) == "cancelled":
            JOB.update({"state": "cancelled", "step": "Отменено"})
            log("Отменено — возвращаю настройки")
            report["problems"].append("Запуск отменён пользователем")
        else:
            JOB.update({"state": "error", "error": str(e), "step": "Ошибка"})
            log("Ошибка: " + str(e))
            report["problems"].append(str(e))
        rv = revert_all()
        report["revertedOnAbort"] = rv["results"]
    except Exception as e:
        report["scenarios"] = scens
        JOB.update({"state": "error", "error": "%s: %s" % (type(e).__name__, e), "step": "Ошибка"})
        core.log("engineer crash: " + traceback.format_exc())
        report["problems"].append("%s: %s" % (type(e).__name__, e))
        report["revertedOnAbort"] = revert_all()["results"]
    finally:
        report["finishedAt"] = core.now_iso()
        report["state"] = JOB.get("state")
        report.setdefault("table", build_table(scens, pb))
        core.write_json(os.path.join(eng_dir(), eid + ".json"), report)
        core.add_event("engineer", "Режим инженера: %s — %s" % (pb.get("title"), (report.get("recommended") or {}).get("title") or JOB.get("state")), engineerId=eid, state=JOB.get("state"))


# ───────── отчёты ─────────
def list_reports():
    out = []
    d = eng_dir()
    for f in sorted(os.listdir(d)):
        if f.startswith("eng-") and f.endswith(".json"):
            r = core.read_json(os.path.join(d, f))
            if r:
                out.append({"id": r["id"], "ts": r["ts"], "state": r.get("state"), "title": (r.get("playbook") or {}).get("title"), "recommended": (r.get("recommended") or {}).get("title")})
    return out


def get_report(rid):
    import re
    if not re.match(r"^[\w-]+$", rid):
        return None
    return core.read_json(os.path.join(eng_dir(), rid + ".json"))
