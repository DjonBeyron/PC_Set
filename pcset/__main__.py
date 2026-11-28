import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pcset import core
os.makedirs(core.DATA, exist_ok=True)
if sys.stdout is None or sys.stderr is None or core.IS_WIN:   # без консоли — пишем лог в файл
    _log = open(os.path.join(core.DATA, "app.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log
from pcset import server
server.serve()
