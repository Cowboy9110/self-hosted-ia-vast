"""Small JSON state kept in <state dir>: which instance we started, when it became ready, the stop flag."""
import json
import os
import time

from . import config


def _f(name):
    return config.state_dir() / name


def save_session(**kw):
    config.ensure_dirs()
    tmp = _f("session.json.tmp")
    tmp.write_text(json.dumps(kw))
    os.replace(tmp, _f("session.json"))


def session():
    try:
        return json.loads(_f("session.json").read_text())
    except (OSError, ValueError):
        return {}


def clear_session():
    for n in ("session.json", "ready_at", "guard-failures"):
        try:
            _f(n).unlink()
        except OSError:
            pass


def mark_ready():
    _f("ready_at").write_text(str(int(time.time())))


def ready_at():
    try:
        return int(_f("ready_at").read_text())
    except (OSError, ValueError):
        return 0


def stop_flag(set_it=None):
    f = _f("stop-requested")
    if set_it is True:
        f.write_text(str(int(time.time())))
    elif set_it is False:
        f.unlink(missing_ok=True)
    return f.exists()


def busy(pid=None):
    """`up`/`down` write their pid here while they work; the guard leaves everything alone meanwhile."""
    f = _f("busy.pid")
    if pid is True:
        f.write_text(str(os.getpid()))
    elif pid is False:
        f.unlink(missing_ok=True)
    try:
        p = int(f.read_text())
        os.kill(p, 0)
        return True
    except (OSError, ValueError):
        return False


def log(name, line):
    try:
        with open(_f(name), "a") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


LABEL_PREFIX = "self-hosted-ia-"   # long on purpose: a short `ia-` could match machines rented by other scripts


def own(instances):
    """Only the instances ia created (label `self-hosted-ia-<profile>`). Anything else on the Vast.ai account is never
    touched: not counted, not stopped, not destroyed."""
    return [i for i in instances if str(i.get("label") or "").startswith(LABEL_PREFIX)]
