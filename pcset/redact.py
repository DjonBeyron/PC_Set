"""Маскирование личных данных перед выгрузкой в репозиторий."""
import os, re, socket

def _terms():
    t = []
    for v in (os.environ.get("USERNAME"), os.environ.get("USER"), os.environ.get("COMPUTERNAME"), socket.gethostname()):
        if v and len(v) >= 3 and v.lower() not in ("root", "user", "administrator", "admin") and v not in t:
            t.append(v)
    return t

DROP_KEYS = {"serial", "serialnumber", "mac", "macaddress", "ip", "ipaddress", "productkey", "token", "uuid", "userName".lower(), "domain"}

def redact(obj, terms=None):
    terms = _terms() if terms is None else terms
    pats = [re.compile(re.escape(x), re.I) for x in terms]
    def s(v):
        v = re.sub(r"(?i)([A-Z]:\\Users\\)[^\\\"]+", r"\1<user>", v)
        for p in pats:
            v = p.sub("<redacted>", v)
        v = re.sub(r"\b([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b", "<mac>", v)
        return v
    def walk(o):
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items() if str(k).lower() not in DROP_KEYS}
        if isinstance(o, list):
            return [walk(x) for x in o]
        if isinstance(o, str):
            return s(o)
        return o
    return walk(obj)
