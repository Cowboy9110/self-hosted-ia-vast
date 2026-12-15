"""The guard: nothing should cost money without being used. Rules, in this order:
  1. an instance that is not running for 20+ min (a stopped instance still bills its disk) -> destroyed
  2. an instance older than `max_session_hours` -> destroyed, whatever happens
  3. no request to the model for `idle_minutes` AND the GPU idle -> destroyed
     (a long answer still being generated keeps the GPU busy: it is never cut)
  4. the machine does not answer for ~10 min in a row -> destroyed
  5. `up` was killed before the model was ready, or a destruction was not confirmed -> destroyed, retried until it works
No instance left -> the tunnel is closed."""
import fcntl
import os
import time

from . import bootgen, config, state, tunnel
from .remote import Remote
from .util import _, run


def check(cfg, vast, remote_cls=Remote, dry_run=False, now=None):
    """Returns a short string describing what was decided (also used by tests)."""
    now = now or time.time()
    if state.busy():
        return "busy"
    insts = state.own(vast.instances())   # never touch an instance gpuhop did not create
    if not insts:
        state.clear_session()
        if not dry_run:
            tunnel.stop()
        return "none"
    inst = insts[0]
    age_min = int((now - (inst.get("start_date") or now)) / 60)
    start = int(inst.get("start_date") or now)

    def cut(why):
        state.log("guard.log", f"{time.strftime('%F %T')} AUTO-STOP: {why}")
        if dry_run:
            return f"would-destroy: {why}"
        refused = [i["id"] for i in insts if not vast.destroy(i["id"])]
        tunnel.stop()
        if refused:   # still billed: remember it, the next check tries again
            state.save_session(**dict(state.session(), condemned=True))
            state.log("guard.log", f"{time.strftime('%F %T')} destruction refused by Vast: {refused}, will retry")
            return f"destroy-failed: {why}"
        state.clear_session()
        return f"destroyed: {why}"

    sess = state.session()
    if sess.get("condemned"):
        return cut("destruction to finish")
    if sess.get("instance") and not sess.get("ready") and sess["instance"] in [i["id"] for i in insts]:
        return cut("start interrupted")   # `up` is not running any more (see busy above) and never finished
    if inst.get("actual_status") != "running":
        return cut(f"instance {inst.get('actual_status')} for {age_min} min") if age_min >= 20 else "starting"
    if age_min >= cfg["max_session_hours"] * 60:
        return cut(f"older than max_session_hours ({cfg['max_session_hours']} h)")
    ip, port = sess.get("ip"), sess.get("port")
    if not ip:
        return cut(f"never became ready after {age_min} min") if age_min >= 30 else "starting"
    rc, out, _e = remote_cls(ip, port).script(bootgen.IDLE_PROBE, timeout=60)
    parts = out.strip().splitlines()[-1].split() if out.strip() else []
    if len(parts) != 2 or parts[0] not in ("0", "1") or not parts[1].isdigit():
        fails_f = config.state_dir() / "guard-failures"
        try:
            n = int(fails_f.read_text()) + 1
        except (OSError, ValueError):
            n = 1
        if not dry_run:
            fails_f.write_text(str(n))
        state.log("guard.log", f"{time.strftime('%F %T')} silent probe ({n}/5)")
        return cut("machine unreachable for ~10 min") if n >= 5 else f"silent-probe {n}/5"
    (config.state_dir() / "guard-failures").unlink(missing_ok=True)
    busy_gpu, last = int(parts[0]), int(parts[1])
    if busy_gpu:
        return "working"
    ref = max(last, state.ready_at() if state.ready_at() >= start else 0)
    if ref <= 0:
        return cut(f"never ready nor used after {age_min} min") if age_min >= 30 else "no-reference"
    idle = int((now - ref) / 60)
    if idle >= cfg["idle_minutes"]:
        return cut(f"no activity for {idle} min")
    return f"idle {idle}/{cfg['idle_minutes']} min"


def watch(cfg, vast, remote_cls=Remote, every=120, sleep=time.sleep):
    """Loop until no instance is left. Only one watcher runs at a time (file lock)."""
    config.ensure_dirs()
    lock = open(config.state_dir() / "watch.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return "already-running"
    while True:
        try:
            r = check(cfg, vast, remote_cls)
        except Exception as e:   # a network hiccup must never kill the watcher
            state.log("guard.log", f"{time.strftime('%F %T')} error: {e}")
            r = "error"
        if r == "none":
            return "none"
        sleep(every)


def watcher_alive():
    f = config.state_dir() / "watch.lock"
    try:
        with open(f, "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
