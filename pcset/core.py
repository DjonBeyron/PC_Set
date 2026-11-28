"""Пути, настройки, JSON-хранилище, запуск процессов."""
import json, os, sys, time, subprocess, threading, hashlib, re, uuid, tempfile, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
IS_WIN = os.name == "nt"
LOCK = threading.RLock()


BOOT_VERSION = None  # версия кода, загруженного в память (может отличаться от version.json после обновления файлов)


def log(msg):
    """Строка в data/app.log (его копирует двойной клик по версии)."""
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "app.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg).rstrip() + "\n")
    except Exception:
        pass


def boot_version():
    global BOOT_VERSION
    if BOOT_VERSION is None:
        BOOT_VERSION = version()
    return BOOT_VERSION


def version():
    try:
        return json.load(open(os.path.join(ROOT, "version.json"), encoding="utf-8"))["version"]
    except Exception:
        return "?"


def ensure(*parts):
    p = os.path.join(DATA, *parts)
    os.makedirs(p, exist_ok=True)
    return p


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def new_id(prefix=""):
    return prefix + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


_WLOCK = threading.Lock()


def write_json(path, obj):
    """Атомарная запись: уникальный временный файл + блокировка (параллельные записи одного файла не конфликтуют)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with _WLOCK:
        tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        for i in range(8):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.15)
        os.replace(tmp, path)


DEFAULT_SETTINGS = {
    "repo": "DjonBeyron/PC_Set",
    "branch": "main",
    "token": "",
    "machineLabel": "",
    "port": 8765,
    "diskTestDir": "",
    "diskTestMB": 2048,
    "sustainedSec": 20,
    "redact": True,
    "updateBranch": "",
    "setupDone": False,
    "idleSec": 90,
    "aePath": "",
    "aeParams": {},
}


def settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(os.path.join(DATA, "settings.json"), {}) or {})
    return s


def save_settings(patch):
    with LOCK:
        s = settings()
        for k, v in patch.items():
            if k in DEFAULT_SETTINGS:
                if k == "token" and v == "********":
                    continue
                s[k] = v
        write_json(os.path.join(DATA, "settings.json"), s)
        return s


def public_settings():
    s = settings()
    s["tokenSet"] = bool(s.get("token"))
    s["token"] = "********" if s["token"] else ""
    return s


def machine_id():
    """Стабильный анонимный id машины (sha256 от MachineGuid)."""
    raw = None
    if IS_WIN:
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
            raw = winreg.QueryValueEx(k, "MachineGuid")[0]
        except Exception:
            pass
    if not raw:
        raw = read_json(os.path.join(DATA, "machine.json"), {}).get("raw")
        if not raw:
            raw = uuid.uuid4().hex
            write_json(os.path.join(DATA, "machine.json"), {"raw": raw})
    return hashlib.sha256(raw.encode()).hexdigest()[:8]


def machine_slug():
    lab = settings().get("machineLabel") or "pc"
    lab = re.sub(r"[^A-Za-z0-9_-]+", "-", lab.strip()).strip("-").lower() or "pc"
    return "%s-%s" % (lab, machine_id())


def is_admin():
    if not IS_WIN:
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


_pw_cache = {"t": 0, "v": None}


def power_status():
    """Живое состояние питания. onAC=True, если подключена зарядка. Источники: GetSystemPowerStatus (флаг зарядки тоже считается),
    при сомнении — WMI root\\wmi BatteryStatus (PowerOnline/Charging). Результат кэшируется на 4 с."""
    if not IS_WIN:
        return {"onAC": None, "batteryPct": None}
    if time.time() - _pw_cache["t"] < 4 and _pw_cache["v"]:
        return _pw_cache["v"]
    res = {"onAC": None, "batteryPct": None, "raw": {}}
    try:
        import ctypes
        from ctypes import wintypes

        class SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]
        s = SPS()
        ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
        res["raw"] = {"ACLineStatus": s.ACLineStatus, "BatteryFlag": s.BatteryFlag, "pct": s.BatteryLifePercent}
        res["batteryPct"] = s.BatteryLifePercent if s.BatteryLifePercent <= 100 else None
        res["noBattery"] = bool(s.BatteryFlag & 128)
        charging = bool(s.BatteryFlag & 8) and s.BatteryFlag != 255
        if s.ACLineStatus == 1 or charging:
            res["onAC"] = True
        elif s.ACLineStatus == 0:
            res["onAC"] = False
    except Exception:
        pass
    if res["onAC"] is not True and not res.get("noBattery"):
        # второе мнение: WMI (у ноутбуков с USB-C зарядкой ACLineStatus иногда врёт)
        rc, out, _ = run([powershell_exe(), "-NoProfile", "-Command",
                          "$b=Get-CimInstance -Namespace root\\wmi BatteryStatus | Select-Object -First 1; if($b){ \"$($b.PowerOnline)|$($b.Charging)|$($b.Discharging)\" }"], timeout=10)
        res["raw"]["wmi"] = out.strip()
        p = out.strip().split("|")
        if len(p) == 3:
            if p[0].lower() == "true" or p[1].lower() == "true":
                res["onAC"] = True
            elif p[2].lower() == "true" and res["onAC"] is None:
                res["onAC"] = False
    _pw_cache.update({"t": time.time(), "v": res})
    return res


def pyw():
    """Интерпретатор без консольного окна (pythonw.exe), если есть."""
    d, n = os.path.split(sys.executable)
    w = os.path.join(d, "pythonw.exe")
    return w if IS_WIN and os.path.exists(w) else sys.executable


def respawn(extra=()):
    """Запустить новый экземпляр приложения скрыто (для обновления/перезапуска)."""
    return subprocess.Popen([pyw(), "-m", "pcset", "--no-browser", "--restart"] + list(extra), cwd=ROOT, creationflags=(0x08000000 | 0x00000008) if IS_WIN else 0,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def kill_other_copies():
    """Одна копия на ПК: завершить все остальные экземпляры PC SET (из любых папок) вместе с их датчиками."""
    me = os.getpid()
    if IS_WIN:
        script = os.path.join(ROOT, "scripts", "killall.ps1")
        if os.path.exists(script):
            rc, out, err = ps_file(script, args=["-ExcludePid", str(me)], timeout=30)
            log("killall: %s %s" % (out.strip().replace("\n", "; ")[-300:], err.strip()[-200:]))
        return
    for pid in [p for p in os.listdir("/proc") if p.isdigit()]:
        try:
            args = open("/proc/%s/cmdline" % pid, "rb").read().split(b"\0")
            if int(pid) != me and b"-m" in args and args[args.index(b"-m") + 1:args.index(b"-m") + 2] == [b"pcset"]:
                os.kill(int(pid), 9)
        except Exception:
            pass


def respawn_and_exit():
    """Запустить новую копию и завершиться; если новая не стартовала — остаёмся работать и пишем в лог."""
    try:
        p = respawn()
        time.sleep(1.0)
        if p.poll() is not None:
            log("перезапуск: новый процесс сразу завершился (код %s)" % p.returncode)
            return False
    except Exception as e:
        log("перезапуск не удался: %s" % e)
        return False
    os._exit(0)


def popen_flags():
    return 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW


def _dec(b):
    """Вывод процесса: UTF-8, иначе кодовая страница консоли (OEM) — иначе русский текст превращается в «????»."""
    if not b:
        return ""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        pass
    if IS_WIN:
        try:
            import ctypes
            return b.decode("cp%d" % ctypes.windll.kernel32.GetOEMCP(), "replace")
        except Exception:
            pass
    return b.decode("utf-8", "replace")


def run(cmd, timeout=120, cwd=None, env=None):
    """Запуск процесса -> (returncode, stdout, stderr). Текст в UTF-8."""
    e = dict(os.environ)
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=cwd, env=e, creationflags=popen_flags())
        return p.returncode, _dec(p.stdout), _dec(p.stderr)
    except subprocess.TimeoutExpired as ex:
        return -9, (ex.stdout or b"").decode("utf-8", "replace"), "timeout"
    except Exception as ex:
        return -1, "", str(ex)


def powershell_exe():
    return "powershell.exe" if IS_WIN else (shutil.which("pwsh") or "pwsh")


def ps_file_utf8(path, args=(), timeout=600, env=None, cwd=None):
    """Запуск .ps1 с принудительным UTF-8 на выводе (иначе русский текст превращается в «?????» на ПК с OEM-кодировкой 437/850)."""
    q = str(path).replace("'", "''")
    a = " ".join("'%s'" % str(x).replace("'", "''") for x in args)
    cmd_s = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $OutputEncoding=[System.Text.Encoding]::UTF8; "
             "try { & '%s' %s; $c=$LASTEXITCODE } catch { Write-Output ('ОШИБКА: ' + $_.Exception.Message); $c=1 }; if ($null -eq $c) { $c=0 }; exit $c") % (q, a)
    cmd = [powershell_exe(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd_s]
    return run(cmd, timeout=timeout, env=env, cwd=cwd)


def ps_file(path, args=(), timeout=180, env=None, cwd=None):
    cmd = [powershell_exe(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", path] + list(args)
    return run(cmd, timeout=timeout, env=env, cwd=cwd)


# ---- события (история манипуляций) ----
def history_path():
    return os.path.join(DATA, "history.json")


def load_history():
    h = read_json(history_path(), None)
    if not h:
        h = {"schema": 1, "machineId": machine_id(), "events": []}
    return h


def add_event(type_, title, **extra):
    """Добавить событие в history.json: snapshot|benchmark|fix_applied|fix_undone|comment|upload|update."""
    with LOCK:
        h = load_history()
        ev = {"id": new_id("e-"), "ts": now_iso(), "type": type_, "title": title, "appVersion": version()}
        ev.update(extra)
        h["events"].append(ev)
        h["machineId"] = machine_id()
        write_json(history_path(), h)
        return ev
