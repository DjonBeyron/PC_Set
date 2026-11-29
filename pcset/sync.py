"""Выгрузка логов в GitHub одним коммитом (Git Data API). Режимы: «дополнить» (ничего не удаляем) и «заменить»."""
import base64, json, os, urllib.request, urllib.error, time
from . import core, redact, bench, analyzer, diag, sensors, compare

API = os.environ.get("PCSET_GH_API", "https://api.github.com")


class GhError(Exception):
    pass


def _req(method, path, token, body=None, tries=7):
    """Запрос к GitHub с повторами при сбоях сети/TLS (VPN, прокси, антивирус иногда рвут соединение). Все вызовы повторяемы безопасно."""
    import ssl, time as _t
    last = None
    for attempt in range(1, tries + 1):
        try:
            return _req_once(method, path, token, body)
        except GhError as e:
            if getattr(e, "retry", False) and attempt < tries:
                last = e
                core.log("github %s %s: сбой сети (попытка %d/%d): %s" % (method, path.split("/")[-1], attempt, tries, e))
                _t.sleep(min(1.5 * attempt, 8))
                continue
            raise
    raise last


def _req_once(method, path, token, body=None):
    url = path if path.startswith("http") else API + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "pc-set", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")
        if e.code == 403 and "not accessible by personal access token" in msg:
            repo = path.split("/repos/")[-1].split("/git")[0].split("/contents")[0] if "/repos/" in path else "репозиторий"
            raise GhError("У токена нет права записи в %s. Откройте https://github.com/settings/personal-access-tokens → ваш токен → "
                          "«Repository access» = Only select repositories → PC_Set, и «Repository permissions → Contents» = Read and write → Update. "
                          "Новый токен создавать не нужно, права применяются сразу. (GitHub: %s %s → 403)" % (repo, method, path.split("/")[-1]))
        if e.code == 401:
            raise GhError("GitHub отклонил токен (401): он неверный, просрочен или удалён. Создайте новый и вставьте в Настройки.")
        ex = GhError("%s %s → %s %s" % (method, path, e.code, msg[:300]))
        ex.retry = e.code in (500, 502, 503, 504)
        raise ex
    except Exception as e:  # ssl.SSLError, ConnectionError, timeout, URLError
        ex = GhError("%s %s → %s%s" % (method, path, e, " (обрыв TLS: проверьте VPN/прокси/антивирус — Karing, Happ и т. п.)" if "SSL" in str(e) or "ssl" in str(e) else ""))
        ex.retry = True
        raise ex


def check(s=None):
    s = s or core.settings()
    if not s.get("token"):
        raise GhError("Не задан токен GitHub (Настройки)")
    info = _req("GET", "/repos/" + s["repo"], s["token"])
    push, err = True, None
    try:  # реальная проверка записи: безвредный blob (без ссылок на него, GitHub его сам удалит)
        _req("POST", "/repos/%s/git/blobs" % s["repo"], s["token"], {"content": "pc-set access check", "encoding": "utf-8"})
    except GhError as e:
        push, err = False, str(e)
    return {"private": info.get("private"), "push": push, "error": err, "defaultBranch": info.get("default_branch"), "fullName": info.get("full_name")}


def build_local_files():
    """Файлы отчёта по текущему состоянию (без префикса папки)."""
    s = core.settings()
    snap = core.read_json(os.path.join(core.DATA, "latest_snapshot.json")) or {}
    runs = [bench.get_run(r["id"]) for r in bench.list_runs()]
    runs = [r for r in runs if r]
    last = runs[-1] if runs else None
    files = {
        "system.json": snap,
        "findings.json": {"generatedAt": core.now_iso(), "findings": analyzer.analyze(dict(snap, onAC=core.power_status()["onAC"]), last) if snap else []},
        "history.json": core.load_history(),
        "sensors_live.json": {"t": core.now_iso(), "summary": sensors.HUB.snapshot().get("summary"), "sensors": [[x["hw"], x["hwType"], x["type"], x["name"], x["value"], x.get("min"), x.get("max")] for x in ((sensors.HUB.snapshot().get("raw") or {}).get("sensors") or [])]},
        "baseline.json": compare.load_baseline(),
        "telemetry.json": __import__("pcset.telemetry", fromlist=["x"]).summary(24),
        "recommendations.json": __import__("pcset.recs", fromlist=["x"]).load(),
        "meta.json": {"machineId": core.machine_id(), "label": s.get("machineLabel"), "appVersion": core.version(), "uploadedAt": core.now_iso(), "runs": len(runs)},
    }
    for r in runs:
        files["benchmarks/%s.json" % r["id"]] = r
    from . import engineer
    for rep in engineer.list_reports():
        files["engineer/%s.json" % rep["id"]] = engineer.get_report(rep["id"])
    pb = engineer.load_playbook()
    if pb:
        files["engineer/playbook-used.json"] = {k: v for k, v in pb.items() if k != "_path"}
    return files


def with_diag(files):
    """Диагностика (сеть, компоненты, хвост лога) — отдельным файлом с отметкой времени; в режиме «дополнить» старые остаются."""
    files = dict(files)
    files["diagnostics/%s.txt" % time.strftime("%Y%m%d-%H%M%S")] = diag.report()
    return files


def _dump(o):
    return o if isinstance(o, str) else json.dumps(o, ensure_ascii=False, indent=1)


def upload(comment, append=True):
    s = core.settings()
    if not s.get("token"):
        raise GhError("Не задан токен GitHub (Настройки)")
    repo, branch, tok = s["repo"], s["branch"], s["token"]
    prefix = "reports/%s/" % core.machine_slug()
    local = with_diag(build_local_files())
    if s.get("redact", True):
        local = {k: redact.redact(v) for k, v in local.items()}

    # --- текущее состояние ветки
    try:
        try:
            ref = _req("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch), tok)
        except GhError as e0:
            from .updater import FALLBACK_BRANCH
            if ("404" in str(e0)) and branch != FALLBACK_BRANCH:  # ветки нет — пишем в ветку разработки
                core.log("ветка %s не найдена, использую %s" % (branch, FALLBACK_BRANCH))
                branch = FALLBACK_BRANCH
                ref = _req("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch), tok)
            else:
                raise
    except GhError as e:
        if "404" in str(e) or "409" in str(e):
            # пустой репозиторий/нет ветки — создаём первый коммит через Contents API
            _req("PUT", "/repos/%s/contents/reports/.gitkeep" % repo, tok, {"message": "PC SET: init reports", "content": base64.b64encode(b"").decode(), "branch": branch})
            ref = _req("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch), tok)
        else:
            raise
    head = ref["object"]["sha"]
    commit = _req("GET", "/repos/%s/git/commits/%s" % (repo, head), tok)
    tree = _req("GET", "/repos/%s/git/trees/%s?recursive=1" % (repo, commit["tree"]["sha"]), tok)
    remote = {t["path"]: t for t in tree.get("tree", []) if t["type"] == "blob" and t["path"].startswith(prefix)}

    def remote_text(rel):
        t = remote.get(prefix + rel)
        if not t:
            return None
        b = _req("GET", "/repos/%s/git/blobs/%s" % (repo, t["sha"]), tok)
        return base64.b64decode(b["content"]).decode("utf-8", "replace")

    stamp = time.strftime("%Y-%m-%d %H:%M")
    new_comment = ("## %s\n\n%s\n" % (stamp, comment.strip())) if comment and comment.strip() else ""
    out = {}
    for rel, obj in local.items():
        out[rel] = _dump(obj)
    if append:
        # история: объединяем события по id
        rh = remote_text("history.json")
        if rh:
            try:
                old = json.loads(rh)
                ev = {e["id"]: e for e in old.get("events", [])}
                for e in json.loads(out["history.json"]).get("events", []):
                    ev[e["id"]] = e
                merged = json.loads(out["history.json"])
                merged["events"] = sorted(ev.values(), key=lambda e: e.get("ts", ""))
                out["history.json"] = _dump(merged)
            except Exception:
                pass
        prev = remote_text("comments.md") or ""
        base = prev.rstrip() if prev.strip() else "# Комментарии"
        out["comments.md"] = base + ("\n\n" + new_comment if new_comment else "") + "\n"
    else:
        out["comments.md"] = "# Комментарии\n\n" + new_comment

    entries = []
    for rel, text in out.items():
        blob = _req("POST", "/repos/%s/git/blobs" % repo, tok, {"content": base64.b64encode(text.encode("utf-8")).decode(), "encoding": "base64"})
        entries.append({"path": prefix + rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    deleted = 0
    if not append:
        keep = {prefix + r for r in out}
        for p in remote:
            if p not in keep:
                entries.append({"path": p, "mode": "100644", "type": "blob", "sha": None})
                deleted += 1
    newtree = _req("POST", "/repos/%s/git/trees" % repo, tok, {"base_tree": commit["tree"]["sha"], "tree": entries})
    msg = "PC SET: логи %s (%s)" % (core.machine_slug(), "дополнено" if append else "заменено")
    nc = _req("POST", "/repos/%s/git/commits" % repo, tok, {"message": msg, "tree": newtree["sha"], "parents": [head]})
    _req("PATCH", "/repos/%s/git/refs/heads/%s" % (repo, branch), tok, {"sha": nc["sha"]})
    core.add_event("upload", "Логи выгружены в репозиторий (%s)" % ("дополнить" if append else "заменить"), commit=nc["sha"][:8], files=len(out), deleted=deleted, comment=comment.strip()[:500])
    return {"commit": nc["sha"], "url": "https://github.com/%s/tree/%s/%s" % (repo, branch, prefix.rstrip("/")), "files": sorted(out), "deleted": deleted, "mode": "append" if append else "replace"}


def preview():
    files = build_local_files()
    return {"prefix": "reports/%s/" % core.machine_slug(), "files": {k: len(_dump(v)) for k, v in files.items()}, "redact": core.settings().get("redact", True)}
