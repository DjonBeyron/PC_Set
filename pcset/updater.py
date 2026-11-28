"""Обновление самого приложения из репозитория (zip ветки). Данные в data/ не трогаются."""
import io, json, os, shutil, urllib.request, zipfile, base64
from . import core, sync

SKIP = {"data", "runtime", ".git", "reports", "__pycache__"}


def remote_version():
    s = core.settings()
    br = s.get("updateBranch") or s["branch"]
    hdr = {"User-Agent": "pc-set", "Accept": "application/vnd.github+json"}
    if s.get("token"):
        hdr["Authorization"] = "Bearer " + s["token"]
    req = urllib.request.Request("https://api.github.com/repos/%s/contents/version.json?ref=%s" % (s["repo"], br), headers=hdr)
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.loads(r.read().decode())
    return json.loads(base64.b64decode(j["content"]).decode())["version"]


def check():
    cur = core.version()
    try:
        rv = remote_version()
    except Exception as e:
        return {"current": cur, "error": str(e)}
    return {"current": cur, "remote": rv, "available": rv != cur}


def apply_update():
    s = core.settings()
    br = s.get("updateBranch") or s["branch"]
    hdr = {"User-Agent": "pc-set"}
    if s.get("token"):
        hdr["Authorization"] = "Bearer " + s["token"]
    req = urllib.request.Request("https://api.github.com/repos/%s/zipball/%s" % (s["repo"], br), headers=hdr)
    with urllib.request.urlopen(req, timeout=120) as r:
        buf = io.BytesIO(r.read())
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
