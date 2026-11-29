"""Локальный HTTP-сервер: статика UI + JSON API. Слушает только 127.0.0.1."""
import json, os, subprocess, sys, time, threading, time, traceback, mimetypes, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from . import telemetry, adobe, recs, engineer, diag, core, collector, sensors, bench, components, analyzer, compare, fixes, sync, updater

UI = os.path.join(core.ROOT, "ui")
_snap_job = {"state": "idle"}
RESTART = {"flag": False}


def _snapshot_bg(note=""):
    if _snap_job.get("state") == "running":
        return
    _snap_job.update({"state": "running", "error": None, "pct": 0, "label": "Запуск…"})
    def w():
        try:
            collector.snapshot_and_save(note, lambda p, l: _snap_job.update({"pct": p, "label": l}))
            _snap_job["state"] = "done"
        except Exception as e:
            _snap_job.update({"state": "error", "error": str(e)})
    threading.Thread(target=w, daemon=True).start()


def api_get(path, q):
    if path == "/api/state":
        return {"version": core.version(), "bootVersion": core.boot_version(), "root": core.ROOT, "pid": os.getpid(), "admin": core.is_admin(), "windows": core.IS_WIN, "machineId": core.machine_id(), "slug": core.machine_slug(),
                "settings": core.public_settings(), "components": components.status(), "snapshotJob": _snap_job, "bench": bench.status(),
                "hasSnapshot": bool(collector.latest()), "baselineId": (compare.load_baseline() or {}).get("first"), "power": core.power_status(), "suites": {k: v["label"] for k, v in bench.SUITES.items()}, "defaultSuites": bench.DEFAULT_SUITES,
                "csc": bool(bench.find_csc()), "requirements": components.requirements(), "setupRunning": components.SETUP["running"]}
    if path == "/api/snapshot":
        return collector.latest() or {}
    if path == "/api/findings":
        snap = collector.latest() or {}
        runs = bench.list_runs()
        last = bench.get_run(runs[-1]["id"]) if runs else None
        if snap:
            snap = dict(snap, onAC=core.power_status()["onAC"])  # живое питание, а не из старого снимка
        return analyzer.analyze(snap, last) if snap else []
    if path == "/api/telemetry":
        return telemetry.query(int(q.get("range", ["3600"])[0]))
    if path == "/api/sensors":
        return sensors.HUB.snapshot()
    if path == "/api/recs":
        recs.sync_playbook(engineer.load_playbook())   # подтянуть рекомендации плейбука (после обновления приложения)
        return recs.load()
    if path == "/api/engineer/state":
        pb = engineer.load_playbook()
        return {"adobe": adobe.info(), "playbook": engineer.public_playbook(pb), "job": engineer.status(), "active": engineer.active_list(), "reports": engineer.list_reports(),
                "power": core.power_status(), "admin": core.is_admin()}
    if path == "/api/engineer/report":
        return engineer.get_report(q.get("id", [""])[0]) or {"error": "not found"}
    if path == "/api/bench/live":
        j = bench.status()
        hub = sensors.HUB.snapshot()
        return {"job": j, "ticks": (bench.JOB.get("ticks") or [])[-150:], "sensors": hub["summary"], "history": hub["history"][-100:]}
    if path == "/api/bench/status":
        return bench.status()
    if path == "/api/runs":
        return bench.list_runs()
    if path == "/api/run":
        return bench.get_run(q.get("id", [""])[0]) or {"error": "not found"}
    if path == "/api/compare":
        a, b = bench.get_run(q.get("a", [""])[0]), bench.get_run(q.get("b", [""])[0])
        if not a or not b:
            return {"error": "run not found"}
        res = compare.compare(a, b)
        sa = core.read_json(os.path.join(core.DATA, "snapshots", (a.get("env") or {}).get("snapshotId", "x") + ".json"))
        sb = core.read_json(os.path.join(core.DATA, "snapshots", (b.get("env") or {}).get("snapshotId", "x") + ".json"))
        res["settingsDiff"] = compare.snapshot_diff(sa, sb) if sa and sb else []
        res["a"] = {k: a.get(k) for k in ("id", "ts", "label", "phase")}
        res["b"] = {k: b.get(k) for k in ("id", "ts", "label", "phase")}
        res["events"] = [e for e in core.load_history()["events"] if a["ts"] <= e["ts"] <= b["ts"] and e["type"] in ("fix_applied", "fix_undone", "comment")]
        return res
    if path == "/api/report3":
        runs = [bench.get_run(r["id"]) for r in bench.list_runs()]
        rep = compare.report3([r for r in runs if r])
        if rep.get("latest") and not rep.get("diagnosis"):   # старые замеры без вывода — считаем на лету
            lr = next(r for r in runs if r and r["id"] == rep["latest"]["id"])
            rep["diagnosis"] = analyzer.diagnose(collector.latest() or {}, lr)
        rep["baseline"] = compare.load_baseline()
        return rep
    if path == "/api/history":
        return core.load_history()
    if path == "/api/fixes":
        return fixes.list_fixes()
    if path == "/api/fix/script":
        return {"text": fixes.read_script(q.get("id", [""])[0], q.get("kind", ["apply"])[0])}
    if path == "/api/sync/preview":
        return sync.preview()
    if path == "/api/sync/check":
        return sync.check()
    if path == "/api/diag":
        return {"text": diag.report()}
    if path == "/api/update/check":
        return updater.check()
    return None


def api_post(path, body):
    if path == "/api/settings":
        core.save_settings(body)
        return core.public_settings()
    if path == "/api/snapshot":
        _snapshot_bg(body.get("note", ""))
        return {"ok": True}
    if path == "/api/bench/start":
        bench.start(body.get("suites") or bench.DEFAULT_SUITES, body.get("label", ""), body.get("phase", "other"), body.get("note", ""))
        return {"ok": True}
    if path == "/api/recs/update":
        return recs.update(body["id"], body.get("status"), body.get("note"))
    if path == "/api/engineer/start":
        engineer.start(body.get("confirmed") or [], None, body.get("targets") or [])
        return {"ok": True}
    if path == "/api/engineer/guided/start":
        engineer.guided_start()
        return {"ok": True}
    if path == "/api/engineer/guided/skip":
        engineer.guided_skip()
        return {"ok": True}
    if path == "/api/adobe/reveal":   # показать файл в проводнике (только внутри data/adobe)
        p = os.path.normpath(body.get("path", ""))
        base = os.path.normpath(os.path.join(core.DATA, "adobe"))
        if not p.startswith(base):
            raise RuntimeError("можно открывать только файлы из папки data/adobe")
        if core.IS_WIN:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            subprocess.Popen(["explorer", "/select,", p] if os.path.exists(p) else ["explorer", os.path.dirname(p)], creationflags=core.popen_flags())
        return {"ok": True}
    if path == "/api/engineer/cancel":
        engineer.cancel()
        return {"ok": True}
    if path == "/api/engineer/continue":
        engineer.continue_manual()
        return {"ok": True}
    if path == "/api/engineer/dismiss":
        return engineer.dismiss()
    if path == "/api/engineer/revert":
        return engineer.revert_all()
    if path == "/api/baseline/set":
        return compare.set_baseline(body["id"])
    if path == "/api/bench/cancel":
        bench.cancel()
        return {"ok": True}
    if path == "/api/bench/gpu":
        bench.gpu_submit(body)
        return {"ok": True}
    if path == "/api/fix/apply":
        return fixes.apply(body["id"], body.get("restorePoint", True))
    if path == "/api/fix/undo_deprecated":
        return {"results": fixes.undo_deprecated()}
    if path == "/api/fix/verify":
        return fixes.verify(body["id"], body.get("mode", "apply"))
    if path == "/api/fix/undo":
        return fixes.undo(body["id"])
    if path == "/api/component/install":
        components.install(body["name"])
        return {"ok": True}
    if path == "/api/setup/start":
        components.install_missing()
        return {"ok": True}
    if path == "/api/sensors/restart":
        sensors.HUB.restart(components.lhm_dir())
        return {"ok": True}
    if path == "/api/comment":
        core.add_event("comment", "Комментарий", text=body.get("text", ""), runId=body.get("runId"))
        return {"ok": True}
    if path == "/api/sync/upload":
        return sync.upload(body.get("comment", ""), bool(body.get("append", True)))
    if path == "/api/update/apply":
        r = updater.apply_update()
        RESTART["flag"] = True
        threading.Timer(1.0, core.respawn_and_exit).start()
        return r
    if path == "/api/elevate":
        if not core.IS_WIN:
            return {"error": "только Windows"}
        import ctypes
        ctypes.windll.shell32.ShellExecuteW(None, "runas", core.pyw(), "-m pcset --no-browser --restart", core.ROOT, 0)
        threading.Timer(1.0, lambda: os._exit(0)).start()
        return {"ok": True}
    if path == "/api/restart":
        threading.Timer(0.5, core.respawn_and_exit).start()
        return {"ok": True}
    if path == "/api/quit":
        threading.Timer(0.5, lambda: os._exit(0)).start()
        return {"ok": True}
    return None


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype="application/json; charset=utf-8"):
        b = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _host_ok(self):
        h = (self.headers.get("Host") or "").split(":")[0]
        return h in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        u = urllib.parse.urlparse(self.path)
        if u.path.startswith("/api/"):
            try:
                r = api_get(u.path, urllib.parse.parse_qs(u.query))
                return self._send(404 if r is None else 200, {"error": "not found"} if r is None else r)
            except Exception as e:
                core.log("GET %s: %s\n%s" % (u.path, e, traceback.format_exc()))
                return self._send(500, {"error": str(e)})
        rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        fp = os.path.normpath(os.path.join(UI, rel))
        if not fp.startswith(UI) or not os.path.isfile(fp):
            return self._send(404, b"not found", "text/plain")
        ct = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if ct.startswith("text/") or ct in ("application/javascript", "image/svg+xml"):
            ct += "; charset=utf-8"
        self._send(200, open(fp, "rb").read(), ct)

    def do_POST(self):
        # защита от CSRF с чужих сайтов: принимаем только JSON с нашим Origin/Host
        if not self._host_ok() or not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._send(403, {"error": "forbidden"})
        org = self.headers.get("Origin")
        if org and urllib.parse.urlparse(org).hostname not in ("127.0.0.1", "localhost"):
            return self._send(403, {"error": "bad origin"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            r = api_post(self.path, body)
            self._send(404 if r is None else 200, {"error": "not found"} if r is None else r)
        except Exception as e:
            core.log("POST %s: %s\n%s" % (self.path, e, traceback.format_exc()))
            self._send(500, {"error": str(e)})


def _evict_old(port):
    """Если на порту уже работает (возможно, старая) копия PC SET — просим её закрыться и занимаем порт."""
    import urllib.request
    try:
        urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=2).read()
    except Exception:
        return
    core.log("порт %d занят старой копией PC SET — закрываю" % port)
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/quit" % port, data=b"{}", headers={"Content-Type": "application/json"}), timeout=3).read()
    except Exception:
        pass
    for _ in range(20):
        time.sleep(0.5)
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=1).read()
        except Exception:
            return


def serve():
    s = core.settings()
    if "--restart" in sys.argv:
        time.sleep(1.0)  # дать старому процессу начать выход
    port = int(s.get("port") or 8765)
    core.boot_version()
    core.kill_other_copies()   # жёстко закрыть все остальные копии (в т.ч. из других папок)
    _evict_old(port)
    core.ensure("snapshots")
    telemetry.prune()
    sensors.HUB.start(components.lhm_dir())
    class QuietServer(ThreadingHTTPServer):
        def handle_error(self, request, client_address):  # браузер закрыл вкладку/соединение — не ошибка
            import sys as _s
            if isinstance(_s.exc_info()[1], (ConnectionError, TimeoutError)):
                return
            core.log("server: " + traceback.format_exc())
    httpd = None
    for p in range(port, port + 20):
        try:
            httpd = QuietServer(("127.0.0.1", p), H)
            port = p
            break
        except OSError:
            continue
    if not httpd:
        raise RuntimeError("не удалось занять порт")
    httpd.daemon_threads = True
    url = "http://127.0.0.1:%d/" % port
    print("PC SET %s — %s  (admin=%s)" % (core.version(), url, core.is_admin()))
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: __import__("webbrowser").open(url)).start()
    if not collector.latest():
        _snapshot_bg("первичный")
    if not s.get("setupDone") and any(r["auto"] and not r["ok"] for r in components.requirements()):
        components.install_missing()  # первый запуск: сразу качаем всё недостающее
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
