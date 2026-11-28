"""Диагностика для копирования в чат: окружение, настройки, компоненты, доступность GitHub с этого ПК, хвост лога."""
import os, platform, sys, threading, time, urllib.request, urllib.error
from . import core, components

PROBES = [
    ("raw.githubusercontent.com", "https://raw.githubusercontent.com/DjonBeyron/PC_Set/main/version.json"),
    ("codeload.github.com", "https://codeload.github.com/DjonBeyron/PC_Set/zip/refs/heads/main"),
    ("github.com (релизы)", "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/checksums.sha256"),
    ("api.github.com", "https://api.github.com/rate_limit"),
    ("gyan.dev", "https://www.gyan.dev/ffmpeg/builds/"),
    ("python.org", "https://www.python.org/"),
]


def _probe(name, url, out):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "pc-set", "Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            out[name] = "OK %s (%.1f c)" % (r.status, time.time() - t0)
    except urllib.error.HTTPError as e:
        out[name] = "HTTP %s %s (%.1f c)" % (e.code, e.reason, time.time() - t0)
    except Exception as e:
        out[name] = "ОШИБКА %s: %s" % (type(e).__name__, e)


def report():
    s = core.settings()
    L = ["=== PC SET диагностика %s ===" % core.now_iso(), "версия приложения: %s" % core.version(),
         "python: %s | %s" % (sys.version.split()[0], platform.platform()), "админ: %s | папка: %s | pid: %s | код в памяти: %s | version.json: %s" % (core.is_admin(), core.ROOT, os.getpid(), core.boot_version(), core.version()),
         "репозиторий: %s | ветка: %s | ветка обновлений: %s | токен: %s" % (s["repo"], s["branch"], s.get("updateBranch") or "(та же)", "задан" if s.get("token") else "нет"),
         "питание (сырые значения): %s" % core.power_status()]
    try:
        L.append("системный прокси: %s" % (urllib.request.getproxies() or "нет"))
    except Exception:
        pass
    if core.IS_WIN:  # все запущенные копии приложения (дубликаты из разных папок — частая причина «версия старая»)
        rc, o, _ = core.run([core.powershell_exe(), "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'pcset' -and $_.Name -match 'python' } | ForEach-Object { \"$($_.ProcessId) $($_.ExecutablePath) | $($_.CommandLine)\" }"], timeout=20)
        L.append("запущенные копии PC SET:\n" + (o.strip() or "(не найдено)"))
    L.append("")
    L.append("--- компоненты ---")
    try:
        for r in components.requirements():
            L.append("%s: ok=%s progress=%s" % (r["id"], r["ok"], r.get("progress")))
    except Exception as e:
        L.append("ошибка: %s" % e)
    L.append("")
    L.append("--- доступность сети с этого ПК ---")
    out, th = {}, []
    for n, u in PROBES:
        t = threading.Thread(target=_probe, args=(n, u, out)); t.start(); th.append(t)
    for t in th:
        t.join(15)
    for n, _ in PROBES:
        L.append("%s: %s" % (n, out.get(n, "нет ответа")))
    L.append("")
    L.append("--- последние события ---")
    for e in core.load_history()["events"][-12:]:
        L.append("%s %s %s" % (e["ts"], e["type"], e["title"]))
    L.append("")
    L.append("--- app.log (хвост) ---")
    try:
        L += open(os.path.join(core.DATA, "app.log"), encoding="utf-8", errors="replace").read().splitlines()[-120:]
    except Exception:
        L.append("(лога нет)")
    return "\n".join(L)
