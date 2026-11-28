"""Обновление самого приложения из репозитория (zip ветки). Данные в data/ не трогаются."""
import io, json, os, time, shutil, urllib.request, zipfile, base64
from . import core, sync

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
    raise RuntimeError("; ".join(errs) + ("" if tok else " (для приватного репозитория задайте токен в Настройках)"))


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
    try:  # codeload не тратит лимит API
        data = _get("https://codeload.github.com/%s/zip/refs/heads/%s" % (s["repo"], br), None, 120)
    except Exception:
        if not tok:
            raise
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
    new = core.version()
    core.add_event("update", "Приложение обновлено до %s (файлов: %d)" % (new, n), files=n)
    return {"files": n, "version": new}
