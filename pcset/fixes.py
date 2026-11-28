"""Fix-паки из папки fixes/: просмотр, применение, откат. Каждое применение — снимок до/после и запись в историю."""
import os, re, time, glob, threading
from . import core, collector, compare

FIX_DIR = os.path.join(core.ROOT, "fixes")


def state_path():
    return os.path.join(core.DATA, "fixes_state.json")


def state():
    return core.read_json(state_path(), {}) or {}


def _latest_backup(fid):
    d = os.path.join(core.DATA, "fix_backups", fid)
    try:
        subs = sorted(x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)))
        return os.path.join(d, subs[-1]) if subs else None
    except Exception:
        return None


def _state_for(st, fid):
    """Состояние fix-пака. Если записи нет (приложение закрыли во время применения), но есть бэкап — считаем «применён, не подтверждён»."""
    e = st.get(fid)
    if e and e.get("status") not in ("running",):
        return e
    bk = (e or {}).get("backupDir") or _latest_backup(fid)
    if bk and os.path.isdir(bk) and os.listdir(bk):
        return {"status": "unconfirmed", "backupDir": bk, "recovered": True, "ts": (e or {}).get("ts")}
    return e or {"status": "new"}


def list_fixes():
    st = state()
    out = []
    for f in sorted(glob.glob(os.path.join(FIX_DIR, "*", "fix.json"))):
        m = core.read_json(f)
        if not m or "id" not in m:
            continue
        d = os.path.dirname(f)
        m["scripts"] = {k: m.get(k) for k in ("apply", "undo", "verify") if m.get(k) and os.path.exists(os.path.join(d, m[k]))}
        m["state"] = _state_for(st, m["id"])
        out.append(m)
    return out


def get_fix(fid):
    for m in list_fixes():
        if m["id"] == fid:
            return m
    return None


def read_script(fid, kind):
    m = get_fix(fid)
    if not m or kind not in m["scripts"]:
        return None
    return open(os.path.join(FIX_DIR, fid, m["scripts"][kind]), encoding="utf-8-sig", errors="replace").read()


def _exec(fid, script, backup_dir, timeout=600, env_extra=None):
    d = os.path.join(FIX_DIR, fid)
    path = os.path.join(d, script)
    env = {"PCSET_BACKUP_DIR": backup_dir, "PCSET_FIX_DIR": d}
    env.update(env_extra or {})
    if script.lower().endswith(".ps1"):
        return core.ps_file_utf8(path, timeout=timeout, env=env, cwd=d)
    if script.lower().endswith((".bat", ".cmd")):
        return core.run(["cmd.exe", "/c", path], timeout=timeout, env=env, cwd=d)
    if not core.IS_WIN and script.endswith(".sh"):
        return core.run(["bash", path], timeout=timeout, env=env, cwd=d)
    raise RuntimeError("Неподдерживаемый тип скрипта: " + script)


def _restore_point(title):
    if not core.IS_WIN:
        return "skip(non-windows)"
    cmd = "try{Enable-ComputerRestore -Drive $env:SystemDrive -ErrorAction SilentlyContinue; Checkpoint-Computer -Description '%s' -RestorePointType MODIFY_SETTINGS -ErrorAction Stop; 'ok'}catch{'fail: '+$_.Exception.Message}" % title.replace("'", "")
    rc, out, err = core.run([core.powershell_exe(), "-NoProfile", "-Command", cmd], timeout=120)
    return (out or err).strip()[:200]


FIX_LOCK = threading.Lock()


def _do(fid, kind, restore_point=True, snapshots=True):
    with FIX_LOCK:   # исправления применяются строго по одному
        return _do_locked(fid, kind, restore_point, snapshots)


def _do_locked(fid, kind, restore_point=True, snapshots=True):
    """Применить/откатить fix. Каждый шаг пишется в steps + app.log; сбой снимка/точки восстановления НЕ блокирует сам скрипт."""
    m = get_fix(fid)
    if not m:
        raise RuntimeError("fix не найден: " + fid)
    if kind not in m["scripts"]:
        raise RuntimeError("в fix-паке нет скрипта '%s'" % kind)
    if m.get("requiresAdmin", True) and not core.is_admin():
        raise RuntimeError("Нужны права администратора: нажмите «Запустить от администратора» вверху.")
    st = state()
    cur = _state_for(st, fid) if kind == "undo" else st.get(fid, {})
    backup = cur.get("backupDir") if kind == "undo" and cur.get("backupDir") else os.path.join(core.ensure("fix_backups"), fid, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(backup, exist_ok=True)
    steps = []
    if kind == "apply":  # отметка «идёт применение»: если приложение закроют, состояние восстановится по бэкапу
        st[fid] = {"status": "running", "ts": core.now_iso(), "backupDir": backup}
        core.write_json(state_path(), st)

    def step(name, fn):
        t0 = time.time()
        try:
            r = fn()
            steps.append({"name": name, "ok": True, "detail": (str(r)[:300] if r is not None else ""), "sec": round(time.time() - t0, 1)})
            core.log("fix %s %s: %s ✓ %s" % (fid, kind, name, str(r)[:200] if r is not None else ""))
            return r
        except Exception as e:
            import traceback
            steps.append({"name": name, "ok": False, "detail": "%s: %s" % (type(e).__name__, e), "sec": round(time.time() - t0, 1)})
            core.log("fix %s %s: %s ✖ %s\n%s" % (fid, kind, name, e, traceback.format_exc()))
            return None

    t_all = time.time()
    rp = step("точка восстановления", lambda: _restore_point("PC SET: " + m["title"])) if (restore_point and kind == "apply") else None
    if rp is not None and str(rp).startswith("fail"):
        steps[-1]["ok"] = False
    before = step("снимок системы до", lambda: collector.snapshot_and_save("до %s %s" % (kind, fid))) if snapshots else None
    res = {}

    def run_script():
        rc, out, err = _exec(fid, m["scripts"][kind], backup)
        res.update(rc=rc, out=out, err=err)
        if rc != 0:
            raise RuntimeError("скрипт %s завершился с кодом %s" % (m["scripts"][kind], rc))
        return "код 0"
    step("скрипт " + m["scripts"][kind], run_script)
    # проверка ФАКТИЧЕСКОГО состояния системы (а не кода возврата скрипта)
    verified = None
    if "verify" in m["scripts"] and res.get("rc") == 0:
        vr = {}

        def run_verify():
            rc_v, out_v, err_v = _exec(fid, m["scripts"]["verify"], backup, env_extra={"PCSET_MODE": kind})
            vr.update(rc=rc_v, out=out_v.strip(), err=err_v.strip())
            if rc_v != 0:
                raise RuntimeError("система НЕ подтвердила: " + (out_v.strip() or err_v.strip())[:300])
            return out_v.strip().replace("\n", " | ")[:300]
        step("проверка состояния системы", run_verify)
        verified = vr.get("rc") == 0
    rc = res.get("rc", -1)
    out, err = res.get("out", ""), res.get("err", "")
    ok = rc == 0

    def entry_now(**extra):
        e = {"status": ("applied" if kind == "apply" else "reverted") if ok else "failed", "ts": core.now_iso(), "exitCode": rc, "backupDir": backup,
             "seconds": round(time.time() - t_all, 1), "stdout": out[-4000:], "stderr": err[-2000:], "restorePoint": rp, "steps": steps,
             "beforeSnapshot": (before or {}).get("id"), "diff": [], "lastAction": kind, "verified": verified}
        e.update(extra)
        return e
    # результат сохраняем СРАЗУ после скрипта: если приложение закроют во время «снимка после», факт применения не потеряется
    entry = entry_now()
    st = state(); st[fid] = entry; core.write_json(state_path(), st)
    core.add_event("fix_applied" if kind == "apply" else "fix_undone", "%s: %s %s" % (m["title"], "применён" if kind == "apply" else "откачен", "✓" if ok else "✖ (код %s)" % rc),
                   fixId=fid, ok=ok, verified=verified, exitCode=rc, risk=m.get("risk"), stdout=out[-1500:], stderr=err[-800:], reboot=bool(m.get("reboot")), steps=list(steps))
    after = step("снимок системы после", lambda: collector.snapshot_and_save("после %s %s" % (kind, fid))) if snapshots else None
    diff = compare.snapshot_diff(before, after) if (before and after) else []
    entry = entry_now(afterSnapshot=(after or {}).get("id"), diff=diff)
    st = state(); st[fid] = entry; core.write_json(state_path(), st)
    return entry


def apply(fid, restore_point=True, snapshots=True):
    return _do(fid, "apply", restore_point, snapshots)


def undo(fid, snapshots=True):
    return _do(fid, "undo", False, snapshots)


def verify(fid, mode="apply"):
    """Проверить прямо сейчас, соответствует ли система состоянию «применено» (без изменений в системе)."""
    m = get_fix(fid)
    if not m or "verify" not in m["scripts"]:
        raise RuntimeError("у этого исправления нет проверки")
    st = _state_for(state(), fid)
    backup = st.get("backupDir") or _latest_backup(fid) or core.ensure("fix_backups", fid)
    rc, out, err = _exec(fid, m["scripts"]["verify"], backup, timeout=60, env_extra={"PCSET_MODE": mode})
    res = {"ok": rc == 0, "output": (out.strip() or err.strip())[:600], "ts": core.now_iso(), "mode": mode}
    stt = state()
    e = stt.get(fid)
    if e is not None:
        e["lastVerify"] = res
        core.write_json(state_path(), stt)
    core.log("fix %s verify(%s): %s %s" % (fid, mode, "OK" if res["ok"] else "НЕ ПОДТВЕРЖДЕНО", res["output"][:200]))
    return res


def undo_deprecated():
    """Откатить все применённые исправления, помеченные «не рекомендуется» (строго по очереди). Возвращает список результатов."""
    out = []
    for f in list_fixes():
        if f.get("deprecated") and (f.get("state") or {}).get("status") in ("applied", "unconfirmed") and "undo" in f["scripts"]:
            try:
                e = undo(f["id"])
                out.append({"id": f["id"], "title": f["title"], "status": e["status"], "verified": e.get("verified")})
            except Exception as ex:
                out.append({"id": f["id"], "title": f["title"], "status": "error", "error": str(ex)})
    return out
