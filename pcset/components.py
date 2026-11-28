"""Внешние компоненты с GitHub (бесплатные): LibreHardwareMonitor (датчики), ffmpeg BtbN (монтажные тесты)."""
import json, os, re, shutil, urllib.request, zipfile, threading, time
from . import core

LHM_API = "https://api.github.com/repos/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest"
FFMPEG_API = "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/latest"
PROGRESS = {}


def comp_dir(name):
    return core.ensure("components", name)


def http_json(url):
    hdr = {"User-Agent": "pc-set", "Accept": "application/vnd.github+json"}
    tok = core.settings().get("token")
    if tok:
        hdr["Authorization"] = "Bearer " + tok
    req = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def download(url, dest, key, tries=12):
    """Скачивание с докачкой (Range) и повторами: большие файлы по нестабильной сети/через CDN часто рвутся."""
    import urllib.error
    got, total, last = 0, 0, None
    if os.path.exists(dest):
        os.remove(dest)
    for attempt in range(1, tries + 1):
        try:
            hdr = {"User-Agent": "pc-set"}
            if got:
                hdr["Range"] = "bytes=%d-" % got
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=30) as r:
                if got and getattr(r, "status", 200) != 206:
                    got = 0  # сервер не поддерживает докачку — начинаем заново
                cl = int(r.headers.get("Content-Length") or 0)
                total = got + cl if cl else total
                with open(dest, "ab" if got else "wb") as f:
                    while True:
                        b = r.read(1 << 18)
                        if not b:
                            break
                        f.write(b)
                        got += len(b)
                        PROGRESS[key] = {"got": got, "total": total, "msg": "попытка %d" % attempt}
            if total and got < total:
                raise ConnectionError("получено %d из %d" % (got, total))
            return
        except urllib.error.HTTPError as e:
            if e.code == 416 and total and got >= total:
                return
            last = e
            if e.code in (401, 403, 404):
                break
        except (OSError, ConnectionError) as e:
            last = e
        core.log("download %s: обрыв (попытка %d/%d, получено %d): %r" % (url, attempt, tries, got, last))
        PROGRESS[key] = {"got": got, "total": total, "msg": "обрыв связи, повтор %d/%d" % (attempt, tries)}
        time.sleep(min(2 * attempt, 10))
    raise RuntimeError("не удалось скачать %s: %s" % (url.split("/")[-1], last))


def lhm_dir():
    d = os.path.join(core.DATA, "components", "lhm")
    return d if os.path.exists(os.path.join(d, "LibreHardwareMonitorLib.dll")) else ""


def ffmpeg_path():
    exe = "ffmpeg.exe" if core.IS_WIN else "ffmpeg"
    d = os.path.join(core.DATA, "components", "ffmpeg")
    for root, _, files in os.walk(d):
        if exe in files:
            return os.path.join(root, exe)
    w = shutil.which("ffmpeg")
    if w:
        return w
    if core.IS_WIN:  # установка через winget не всегда обновляет PATH текущего процесса
        import glob
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages")
        for p in glob.glob(os.path.join(base, "Gyan.FFmpeg*", "**", "ffmpeg.exe"), recursive=True):
            return p
    return None


def ffmpeg_version():
    p = ffmpeg_path()
    if not p:
        return None
    rc, out, _ = core.run([p, "-version"], timeout=15)
    return out.splitlines()[0] if out else None


_cache = {"t": 0, "v": None}


def status():
    import time as _t
    if _t.time() - _cache["t"] > 20 or any(isinstance(p, dict) and p.get("done") for p in PROGRESS.values()) and _cache["t"] < _t.time() - 3:
        _cache["v"] = {"ffmpegVersion": ffmpeg_version(), "pawnio": pawnio_installed()}
        _cache["t"] = _t.time()
    c = _cache["v"]
    return {"lhm": {"installed": bool(lhm_dir()), "dir": lhm_dir()}, "ffmpeg": {"installed": bool(ffmpeg_path()), "version": c["ffmpegVersion"]},
            "progress": PROGRESS, "pawnio": c["pawnio"]}


def pawnio_installed():
    if not core.IS_WIN:
        return False
    rc, out, _ = core.run(["sc.exe", "query", "PawnIO"], timeout=10)
    return rc == 0 and "STATE" in out


def install(name):
    """Фоновая установка компонента. Возвращает сразу, прогресс в PROGRESS[name]."""
    def work():
        try:
            PROGRESS[name] = {"got": 0, "total": 0, "msg": "запрос релиза…"}
            if name == "lhm":
                try:
                    rel = http_json(LHM_API)
                    assets = [a for a in rel["assets"] if a["name"].lower().endswith(".zip")]
                    pick = next((a for a in assets if a["name"] == "LibreHardwareMonitor.zip"), None) or next((a for a in assets if "net" not in a["name"].lower()), None) or assets[0]
                    url, pname = pick["browser_download_url"], pick["name"]
                except Exception:  # лимит API — прямая ссылка на последний релиз
                    rel = {}
                    url, pname = "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest/download/LibreHardwareMonitor.zip", "LibreHardwareMonitor.zip"
                dest = os.path.join(comp_dir("_dl"), pname)
                download(url, dest, name)
                target = os.path.join(core.DATA, "components", "lhm")
                shutil.rmtree(target, ignore_errors=True)
                os.makedirs(target)
                with zipfile.ZipFile(dest) as z:
                    z.extractall(target)
                # dll может лежать во вложенной папке — поднять
                if not os.path.exists(os.path.join(target, "LibreHardwareMonitorLib.dll")):
                    for root, _, files in os.walk(target):
                        if "LibreHardwareMonitorLib.dll" in files:
                            for f in os.listdir(root):
                                shutil.move(os.path.join(root, f), os.path.join(target, f))
                            break
                PROGRESS[name] = {"done": True, "msg": rel.get("tag_name", "")}
            elif name == "ffmpeg":
                cands = []
                try:
                    rel = http_json(FFMPEG_API)
                    for rx in (r"win64-gpl-\d", r"win64-lgpl-\d"):
                        for a_ in rel["assets"]:
                            if re.search(rx, a_["name"]) and a_["name"].endswith(".zip"):
                                cands.append((a_["name"], a_["browser_download_url"]))
                except Exception:
                    pass
                if not cands:  # лимит API — прямые ссылки на последние сборки BtbN
                    for v in ("gpl", "lgpl"):
                        cands.append(("ffmpeg-master-latest-win64-%s.zip" % v, "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-%s.zip" % v))
                cands.append(("ffmpeg-release-essentials.zip (gyan.dev)", "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"))
                dest, err, used = os.path.join(comp_dir("_dl"), "ffmpeg.zip"), None, None
                for nm, url in cands:
                    try:
                        PROGRESS[name] = {"got": 0, "total": 0, "msg": nm}
                        download(url, dest, name)
                        with zipfile.ZipFile(dest) as z:
                            z.testzip()
                        used = nm
                        break
                    except Exception as e:
                        err = e
                if not used and core.IS_WIN:
                    core.log("ffmpeg: прямые источники не сработали (%s), пробую winget" % err)
                    PROGRESS[name] = {"got": 0, "total": 0, "msg": "winget (Gyan.FFmpeg)"}
                    rc, o, e2 = core.run(["winget", "install", "--id", "Gyan.FFmpeg", "-e", "--silent", "--accept-source-agreements", "--accept-package-agreements"], timeout=600)
                    core.log("winget ffmpeg rc=%s %s" % (rc, (o + e2)[-300:]))
                    if ffmpeg_path():
                        PROGRESS[name] = {"done": True, "msg": "winget"}
                        return
                if not used:
                    raise RuntimeError(str(err))
                PROGRESS[name] = {"got": 1, "total": 1, "msg": "распаковка…"}
                target = os.path.join(core.DATA, "components", "ffmpeg")
                shutil.rmtree(target, ignore_errors=True)
                os.makedirs(target)
                with zipfile.ZipFile(dest) as z:
                    z.extractall(target)
                PROGRESS[name] = {"done": True, "msg": used}
            elif name == "pawnio":
                rc, out, err = core.run(["winget", "install", "--id", "namazso.PawnIO", "-e", "--silent", "--accept-source-agreements", "--accept-package-agreements"], timeout=300)
                if rc != 0:
                    raise RuntimeError("winget: " + (out + err)[-300:] + " | ручная установка: https://github.com/namazso/PawnIO.Setup/releases")
                PROGRESS[name] = {"done": True, "msg": "ok"}
            else:
                raise RuntimeError("неизвестный компонент")
        except Exception as e:
            import traceback
            core.log("install %s: %s\n%s" % (name, e, traceback.format_exc()))
            PROGRESS[name] = {"error": str(e)}
    threading.Thread(target=work, daemon=True).start()


def requirements():
    """Что нужно приложению. Для каждого пункта: ok, можно ли поставить автоматически, прогресс."""
    from . import bench
    st = status()
    items = []
    if core.IS_WIN:
        items.append({"id": "csc", "title": ".NET csc.exe (компилятор нативного бенчмарка)", "ok": bool(bench.find_csc()), "auto": False,
                      "hint": "входит в Windows; если нет — включите компонент .NET Framework 4.x"})
        items.append({"id": "lhm", "title": "LibreHardwareMonitor (датчики)", "ok": st["lhm"]["installed"], "auto": True})
        items.append({"id": "pawnio", "title": "PawnIO (драйвер: температура и мощность CPU)", "ok": st["pawnio"], "auto": True, "needAdmin": True})
    items.append({"id": "ffmpeg", "title": "ffmpeg (монтажные тесты)", "ok": st["ffmpeg"]["installed"], "auto": True})
    for it in items:
        it["progress"] = PROGRESS.get(it["id"])
    return items


SETUP = {"running": False}


def install_missing():
    """Скачать и поставить всё недостающее последовательно (в фоне)."""
    if SETUP["running"]:
        return
    SETUP["running"] = True

    def work():
        try:
            for it in requirements():
                if it["ok"] or not it["auto"]:
                    continue
                if it.get("needAdmin") and not core.is_admin():
                    PROGRESS[it["id"]] = {"error": "нужны права администратора"}
                    continue
                PROGRESS[it["id"]] = {"got": 0, "total": 0, "msg": "старт"}
                install(it["id"])
                time.sleep(0.5)
                while True:  # install() работает в своём потоке — ждём done/error
                    p = PROGRESS.get(it["id"]) or {}
                    if p.get("done") or p.get("error"):
                        break
                    time.sleep(0.5)
            from . import sensors
            sensors.HUB.restart(lhm_dir())
            s = core.settings()
            core.save_settings({"setupDone": True})
        finally:
            SETUP["running"] = False
    threading.Thread(target=work, daemon=True).start()
