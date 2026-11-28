"""Хранилище рекомендаций: всё, что режим инженера / Claude советует сделать, сохраняется навсегда (data/recommendations.json) и всегда доступно во вкладке «Рекомендации»."""
import hashlib, os, time
from . import core


def path():
    return os.path.join(core.DATA, "recommendations.json")


def load():
    d = core.read_json(path(), {"items": []}) or {"items": []}
    d.setdefault("items", [])
    return d


def _rid(title):
    return "r-" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:10]


def upsert(items, source):
    """Добавить рекомендации (по id; уже существующие сохраняют статус и заметки). Возвращает число новых."""
    d = load()
    have = {x["id"]: x for x in d["items"]}
    added = 0
    for it in items:
        rid = it.get("id") or _rid(it["title"])
        if rid in have:
            e = have[rid]
            for k in ("title", "why", "steps", "app", "level", "kind"):  # тексты обновляются, статус и заметки — нет
                if it.get(k) is not None:
                    e[k] = it[k]
            e["updatedAt"] = core.now_iso()
            continue
        d["items"].append({"id": rid, "title": it["title"], "why": it.get("why", ""), "steps": it.get("steps") or [], "app": it.get("app", "general"),
                           "level": it.get("level", "все"), "kind": it.get("kind", "recommendation"), "who": it.get("who", "вы"), "source": source,
                           "status": "new", "note": "", "createdAt": core.now_iso()})
        added += 1
    core.write_json(path(), d)
    return added


def sync_playbook(pb, source="playbook"):
    if not pb:
        return 0
    items = []
    for r in pb.get("recommendations", []):
        items.append(r)
    for m in pb.get("manualActions", []):
        items.append({"title": m["title"], "why": m.get("why", ""), "app": m.get("app", "general"), "kind": "manual", "steps": m.get("steps")})
    return upsert(items, source + ":" + str(pb.get("id")))


def update(rid, status=None, note=None):
    d = load()
    for x in d["items"]:
        if x["id"] == rid:
            if status in ("new", "done", "dismissed"):
                x["status"] = status
                x["statusAt"] = core.now_iso()
            if note is not None:
                x["note"] = note[:2000]
            core.write_json(path(), d)
            core.add_event("recommendation", "Рекомендация «%s»: %s" % (x["title"][:60], x["status"]), recId=rid, status=x["status"])
            return x
    raise RuntimeError("рекомендация не найдена")
