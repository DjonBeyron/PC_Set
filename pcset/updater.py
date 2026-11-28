"""Обновление самого приложения из репозитория (zip ветки). Данные в data/ не трогаются."""
import io, json, os, time, shutil, urllib.request, zipfile, base64
from . import core, sync

FALLBACK_BRANCH = "claude/gifted-allen-enz9ef"  # пока main не создан/не влит
MIRROR = ("pcset", "ui", "scripts", "bench")   # fixes/ не зеркалим: старые паки нужны для отката уже применённого
SKIP = {"data", "runtime", ".git", "reports", "__pycache__"}


def _get(url, token=None, timeout=60):
    hdr = {"User-Agent": "pc-set", "Cache-Control": "no-cache"}
    if token:
        hdr["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=timeout) as r:
        return r.read()


def remote_version():
    s = core.settings()
    br = s.get("updateBranch") or s["branch"]
    tok = s.get("token")
    errs = []
    for b in dict.fromkeys([br, FALLBACK_BRANCH]):
        try:
            v = _remote_version(s, b, tok, errs)
            if b != br:
                core.log("ветка %s недоступна, версия взята из %s" % (br, b))
                s["_usedBranch"] = b
            return v
        except Exception as e:
            errs.append("%s: %s" % (b, e))
    raise RuntimeError("; ".join(errs) + ("" if tok else " (для приватного репозитория задайте токен в Настройках)"))


def _remote_version(s, br, tok, errs):
    # 0) zip ветки с codeload (~150 КБ): свежий, без кэша raw.githubusercontent
    try:
        z = zipfile.ZipFile(io.BytesIO(_get("https://codeload.github.com/%s/zip/refs/heads/%s" % (s["repo"], br), None, 60)))
        vn = next(n for n in z.namelist() if n.count("/") == 1 and n.endswith("/version.json"))
        return json.loads(z.read(vn).decode("utf-8-sig"))["version"]
    except Exception as e:
        errs.append("codeload: %s" % e)
    # 1) raw.githubusercontent.com — не тратит лимит API (публичный репозиторий)
    try:
        return json.loads(_get("https://raw.githubusercontent.com/%s/%s/version.json?t=%d" % (s["repo"], br, int(time.time()))).decode())["version"]
    except Exception as e:
        errs.append("raw: %s" % e)
    # 2) API с токеном (приватный репозиторий)
    if tok:
        try:
            j = json.loads(_get("https://api.github.com/repos/%s/contents/version.json?ref=%s" % (s["repo"], br), tok).decode())
            return json.loads(base64.b64decode(j["content"]).decode())["version"]
        except Exception as e:
            errs.append("api: %s" % e)
    raise RuntimeError("ветка %s: %s" % (br, "; ".join(errs[-2:])))


def check():
    cur = core.version()
    try:
        rv = remote_version()
    except Exception as e:
        core.log("update check: %s" % e)
        return {"current": cur, "error": str(e)}
    return {"current": cur, "remote": rv, "available": rv != cur}


def apply_update():
    s = core.settings()
    br = s.get("updateBranch") or s["branch"]
    tok = s.get("token")
    data = None
    for b in dict.fromkeys([br, FALLBACK_BRANCH]):
        try:  # codeload не тратит лимит API
            data = _get("https://codeload.github.com/%s/zip/refs/heads/%s" % (s["repo"], b), None, 120)
            br = b
            break
        except Exception as e:
            core.log("codeload %s: %s" % (b, e))
    if data is None and not tok:
        raise RuntimeError("не удалось скачать обновление (ветки %s / %s)" % (br, FALLBACK_BRANCH))
    if data is None:
        data = _get("https://api.github.com/repos/%s/zipball/%s" % (s["repo"], br), tok, 120)
    buf = io.BytesIO(data)
    z = zipfile.ZipFile(buf)
    names = z.namelist()
    top = names[0].split("/")[0] + "/"
    n = 0
    for name in names:
        rel = name[len(top):]
        if not rel or rel.endswith("/"):
            continue
        if rel.split("/")[0] in SKIP:
            continue
        dest = os.path.join(core.ROOT, *rel.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(z.read(name))
        n += 1
    mirrored = 0
    keep = {n[len(top):] for n in names if not n.endswith("/")}
    for d in MIRROR:
        base = os.path.join(core.ROOT, d)
        for root, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for fn in files:
                rel = os.path.relpath(os.path.join(root, fn), core.ROOT).replace(os.sep, "/")
                if rel not in keep:
                    try:
                        os.remove(os.path.join(root, fn)); mirrored += 1
                        core.log("обновление: удалён устаревший файл " + rel)
                    except Exception:
                        pass
    new = core.version()
    try:
        vz = json.loads(z.read(top + "version.json").decode("utf-8-sig"))["version"]
    except Exception:
        vz = new
    if vz != new:
        raise RuntimeError("файлы записаны в %s, но version.json там остался %s (ожидалось %s) — проверьте права на папку" % (core.ROOT, new, vz))
    core.log("обновление: %d файлов -> %s, папка %s, ветка %s" % (n, new, core.ROOT, br))
    core.add_event("update", "Приложение обновлено до %s (файлов: %d)" % (new, n), files=n)
    return {"files": n, "version": new, "root": core.ROOT, "branch": br}
