"""Fix-паки из папки fixes/: просмотр, применение, откат. Каждое применение — снимок до/после и запись в историю."""
import os, re, time, glob
from . import core, collector, compare

FIX_DIR = os.path.join(core.ROOT, "fixes")


def state_path():
    return os.path.join(core.DATA, "fixes_state.json")


def state():
    return core.read_json(state_path(), {}) or {}


def list_fixes():
    st = state()
    out = []
    for f in sorted(glob.glob(os.path.join(FIX_DIR, "*", "fix.json"))):
        m = core.read_json(f)
        if not m or "id" not in m:
            continue
        d = os.path.dirname(f)
        m["scripts"] = {k: m.get(k) for k in ("apply", "undo", "verify") if m.get(k) and os.path.exists(os.path.join(d, m[k]))}
        m["state"] = st.get(m["id"], {"status": "new"})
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


def _exec(fid, script, backup_dir, timeout=600):
    d = os.path.join(FIX_DIR, fid)
    path = os.path.join(d, script)
    env = {"PCSET_BACKUP_DIR": backup_dir, "PCSET_FIX_DIR": d}
    if script.lower().endswith(".ps1"):
        return core.ps_file(path, timeout=timeout, env=env, cwd=d)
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


def _do(fid, kind, restore_point=True, snapshots=True):
    """Применить/откатить fix. Каждый шаг пишется в steps + app.log; сбой снимка/точки восстановления НЕ блокирует сам скрипт."""
    m = get_fix(fid)
    if not m:
        raise RuntimeError("fix не найден: " + fid)
    if kind not in m["scripts"]:
        raise RuntimeError("в fix-паке нет скрипта '%s'" % kind)
    if m.get("requiresAdmin", True) and not core.is_admin():
        raise RuntimeError("Нужны права администратора: нажмите «Запустить от администратора» вверху.")
    st = state()
    cur = st.get(fid, {})
    backup = cur.get("backupDir") if kind == "undo" and cur.get("backupDir") else os.path.join(core.ensure("fix_backups"), fid, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(backup, exist_ok=True)
    steps = []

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
    after = step("снимок системы после", lambda: collector.snapshot_and_save("после %s %s" % (kind, fid))) if snapshots else None
    diff = compare.snapshot_diff(before, after) if (before and after) else []
    rc = res.get("rc", -1)
    out, err = res.get("out", ""), res.get("err", "")
    ok = rc == 0
    entry = {"status": ("applied" if kind == "apply" else "reverted") if ok else "failed", "ts": core.now_iso(), "exitCode": rc, "backupDir": backup,
             "seconds": round(time.time() - t_all, 1), "stdout": out[-4000:], "stderr": err[-2000:], "restorePoint": rp, "steps": steps,
             "beforeSnapshot": (before or {}).get("id"), "afterSnapshot": (after or {}).get("id"), "diff": diff, "lastAction": kind}
    st[fid] = entry
    core.write_json(state_path(), st)
    failed_steps = [s_["name"] for s_ in steps if not s_["ok"]]
    core.add_event("fix_applied" if kind == "apply" else "fix_undone", "%s: %s %s" % (m["title"], "применён" if kind == "apply" else "откачен", "✓" if ok else "✖ (код %s)" % rc),
                   fixId=fid, ok=ok, exitCode=rc, risk=m.get("risk"), stdout=out[-1500:], stderr=err[-800:], diff=diff[:60], reboot=bool(m.get("reboot")),
                   steps=steps, failedSteps=failed_steps)
    return entry


def apply(fid, restore_point=True):
    return _do(fid, "apply", restore_point)


def undo(fid):
    return _do(fid, "undo", False)
