"""`up` and `down`: rent a machine for a profile, check it, load the model, open the tunnel; or destroy everything.

Money rules, all enforced here: one instance at a time; never above the cap; a machine that fails any check is destroyed
at once; an interrupted or failed start destroys the instance it created; at most 2 machines are tried per `up`."""
import base64
import fcntl
import json
import os
import shlex
import signal
import subprocess
import sys
import time

from . import bootgen, chooser, config, machine, profiles, state, tunnel
from .remote import FACADE_PORT, Remote
from .util import IaError, _, fmt_minutes, info, ok, paint, run, warn, err

IMAGE = "nvidia/cuda:12.4.1-base-ubuntu22.04"   # small (~80 MB): no multi-GB image to extract before anything starts
ONSTART = 'printf "%s" "$IA_BOOT" | base64 -d > /root/ia-boot.sh; bash /root/ia-boot.sh'
MAX_MACHINES = 2


class TooSlow(Exception):
    pass


class NotConforming(Exception):
    pass


class SshDown(Exception):
    pass


class StillBilled(IaError):
    """A machine could not be confirmed destroyed: no other one may be rented."""


_STOP_SIGNALS = tuple(getattr(signal, n) for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n))


def _on_stop_signal(*_a):
    raise KeyboardInterrupt


def _set_signals(handler):
    """Ctrl-C, `kill` and a closed terminal (or lost SSH session) must all destroy the machine. Returns the old handlers."""
    return {s: signal.signal(s, handler) for s in _STOP_SIGNALS}


def _restore_signals(old):
    for s, h in old.items():
        signal.signal(s, h if h is not None else signal.SIG_DFL)


def _ask(question, default_no=True):
    try:
        a = input(f"{question} [{'y/N' if default_no else 'Y/n'}] ").strip().lower()
    except EOFError:
        return False
    return a[:1] in ("y", "o") if default_no else a[:1] not in ("n",)


def _stop_if_asked():
    if state.stop_flag():   # `ia down` was run while this start was waiting
        raise IaError(_("Stop requested.", "Arrêt demandé."))


def describe(c, p):
    return (_(f"{c['gpu'].replace('_', ' ')} at ${c['price']}/h ({c['where']}, {c['cpu'].replace('_', ' ')}, RAM {c['ram_gb']} GB, {c['mbit']} Mbit/s)",
              f"{c['gpu'].replace('_', ' ')} à {c['price']} $/h ({c['where']}, {c['cpu'].replace('_', ' ')}, RAM {c['ram_gb']} Go, {c['mbit']} Mbit/s)"))


def estimate(vast, cfg, p):
    cap = config.price_cap_usd(cfg)
    c, n = chooser.choose(vast, p, cap)
    return c, n, cap


def up(cfg, profile_name, *, yes=False, vast=None, remote_cls=Remote, measure=False, sleep=time.sleep, poll=6, engine=None):
    from .vast import Vast
    vast = vast or Vast()
    config.ensure_dirs()
    lock = open(config.state_dir() / "up.lock", "w")   # held until `up` returns, released by the system if it is killed
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise IaError(_("Another `ia up` is already running on this computer: answer it or wait for it to finish.",
                            "Un autre `ia up` est déjà en cours sur cet ordinateur : réponds-lui ou attends qu'il se termine."))
    p = profiles.get(profile_name, engine)
    cap = config.price_cap_usd(cfg)
    existing = state.own(vast.instances())
    if existing:
        ids = ", ".join(str(i["id"]) for i in existing)
        raise IaError(_(f"An instance is already running on your account ({ids}). `ia status` shows it, `ia down` destroys it.",
                            f"Une instance tourne déjà sur ton compte ({ids}). `ia status` l'affiche, `ia down` la détruit."))
    if not tunnel.port_free(cfg["local_port"]):
        tunnel.stop()   # it may be our own tunnel, left over from a machine that is gone
        if not tunnel.port_free(cfg["local_port"]):   # said now, not after paying for the download
            raise IaError(_(f"Local port {cfg['local_port']} is already in use. Change `local_port` in the config or stop the other program.",
                                f"Le port local {cfg['local_port']} est déjà utilisé. Change `local_port` dans la config ou arrête l'autre programme."))
    t0 = time.time()
    state.stop_flag(False)
    state.busy(True)
    exclude, attempt, cur = [], 0, p
    searched = [p["name"]]
    try:
        while True:
            if state.stop_flag():
                raise IaError(_("Stop requested: nothing launched.", "Arrêt demandé : rien n'est lancé."))
            attempt += 1
            if attempt > MAX_MACHINES:
                raise IaError(_(f"{MAX_MACHINES} machines tried without success: giving up (nothing is left running).",
                                    f"{MAX_MACHINES} machines essayées sans succès : abandon (rien ne reste facturé)."))
            info(_(f"Profile '{cur['name']}' (try {attempt}): best value under ${cap}/h, wait ≤ {cur['requirements']['max_wait_min']} min",
                   f"Profil « {cur['name']} » (essai {attempt}) : meilleur rapport qualité/prix sous {cap} $/h, attente ≤ {cur['requirements']['max_wait_min']} min"))
            choice, n = chooser.choose(vast, cur, cap, exclude)
            if choice is None and cur.get("fallback") and cur["fallback"] not in searched:
                warn(_(f"No machine for '{cur['name']}': trying '{cur['fallback']}'.", f"Aucune machine pour « {cur['name']} » : essai de « {cur['fallback']} »."))
                cur = profiles.get(cur["fallback"])
                searched.append(cur["name"])
                attempt -= 1   # nothing was rented: the fallback keeps its two machines
                continue
            if choice is None:
                raise IaError(_("No machine matches under your price cap right now. Try again in a few minutes, or raise `max_price_per_hour`.",
                                    "Aucune machine conforme sous ton plafond pour le moment. Réessaie dans quelques minutes, ou relève `max_price_per_hour`."))
            print("  → " + describe(choice, cur))
            print("  ⏱  " + _(f"Estimated wait: ~{fmt_minutes(choice['total_min'])} before ready ({choice['wait_min']} min of it to download {cur['size_gb']} GB)",
                              f"Attente estimée : ~{fmt_minutes(choice['total_min'])} avant « Prêt » (dont ~{choice['wait_min']} min pour télécharger {cur['size_gb']} Go)"))
            if not yes and not _ask(_("Rent this machine?", "Louer cette machine ?")):
                return None
            try:
                result = _launch(cfg, vast, cur, choice, attempt, remote_cls, sleep, poll, measure, t0)
                return result
            except (TooSlow, NotConforming, SshDown) as e:
                warn(str(e) or e.__class__.__name__)
                exclude.append(choice["machine"])
    finally:
        state.busy(False)


def _destroy_confirmed(vast, ids, sleep, tries=6):
    """Destroy `ids` and every other ia instance, then check Vast's own list. True only when nothing is left.
    `up` refuses to start when an ia instance exists, so any one found here was created by this very start (including
    one whose creation answer was lost)."""
    todo = {i for i in ids if i}
    clean = 0
    for n in range(tries):
        if n:
            sleep(3)
        for i in todo:
            vast.destroy(i)
        try:
            todo = {i["id"] for i in state.own(vast.instances())}
        except Exception:   # list unavailable: we know nothing, so we retry what we know
            clean = 0
            continue
        clean = 0 if todo else clean + 1
        if clean >= (1 if any(ids) else 2):   # id unknown: look twice, a new instance can take a moment to be listed
            return True
    return False


def _find_created(vast, sleep):
    """Vast gave no usable answer to a creation: was the machine created anyway? Returns its id or None."""
    for n in range(3):
        sleep(3)
        found = state.own(vast.instances())
        if found:
            return found[0]["id"]
    return None


def _clean_up(vast, iid, why, sleep):
    """Destroy first, talk afterwards: the terminal may be gone. Raises StillBilled when it cannot be confirmed."""
    old = _set_signals(signal.SIG_IGN)   # a second Ctrl-C must not interrupt the destruction
    try:
        tunnel.stop()
        done = _destroy_confirmed(vast, [iid], sleep)
        if done:
            state.clear_session()
            if iid:
                err(_(f"{why}: instance {iid} destroyed.", f"{why} : instance {iid} détruite."))
            return
        state.save_session(instance=iid, condemned=True)   # the guard keeps trying to destroy it
    finally:
        _restore_signals(old)
    _start_watcher()   # after the restoration: it would inherit the ignored signals
    raise StillBilled(_(f"{why}, and the destruction of instance {iid or '(unknown)'} is NOT confirmed: it may still be BILLED. "
                        "Check https://cloud.vast.ai/instances/ now and destroy it there. ia keeps trying in the background.",
                        f"{why}, et la destruction de l'instance {iid or '(inconnue)'} n'est PAS confirmée : elle est peut-être encore FACTURÉE. "
                        "Vérifie tout de suite sur https://cloud.vast.ai/instances/ et détruis-la là-bas. ia continue d'essayer en arrière-plan."))


def _launch(cfg, vast, p, choice, attempt, remote_cls, sleep, poll, measure, t0):
    boot = bootgen.boot_script(p, cfg)
    b64 = base64.b64encode(boot.encode()).decode()
    iid = None
    old = _set_signals(_on_stop_signal)   # before the creation: no moment when a closed terminal can leave a machine behind
    try:
        iid = vast.create(choice["offer"], IMAGE, p["requirements"]["disk_gb"], f"{state.LABEL_PREFIX}{p['name']}", f"-p 22:22 -e IA_BOOT={b64}", ONSTART)
        if not iid:
            iid = _find_created(vast, sleep)
        if not iid:
            raise SshDown(_("Vast refused to create the instance: next machine.", "Vast a refusé de créer l'instance : machine suivante."))
        state.save_session(instance=iid, profile=p["name"], machine=choice["machine"], price=choice["price"], started=int(time.time()))
        _start_watcher()   # from now on: if this process is killed, the watcher destroys the machine
        ok(_(f"Instance {iid} created: billing has started.", f"Instance {iid} créée : la facturation a commencé."))
        ip, port = _wait_running(vast, iid, sleep, poll)
        remote = remote_cls(ip, port)
        _wait_ssh(remote, sleep)
        _check_machine(remote, p, choice)
        if p["gate_download"]:
            remote.run("touch /workspace/dl/GO")
            ok(_(f"Green light: downloading {p['size_gb']} GB now.", f"Feu vert : téléchargement de {p['size_gb']} Go."))
        _wait_download(remote, p, attempt, sleep)
        _start_engine(remote, p, cfg, sleep)
        remote.run("pkill -f 'tunnel_manager|cloudflared' 2>/dev/null; true")
        tunnel.start(ip, port, cfg["local_port"])
        ok(_(f"Tunnel open: http://127.0.0.1:{cfg['local_port']}", f"Tunnel ouvert : http://127.0.0.1:{cfg['local_port']}"))
        _tool_test(cfg, p)
        if measure:
            _measure(cfg, p, remote, choice, t0)
        state.mark_ready()
        state.save_session(instance=iid, profile=p["name"], machine=choice["machine"], price=choice["price"],
                           started=int(time.time()), ip=ip, port=port, ready=True)
        _start_watcher()   # no-op if it is already running
        ok(_(f"Ready in {fmt_minutes((time.time() - t0) / 60)}. OpenAI-compatible API: http://127.0.0.1:{cfg['local_port']}/v1   (Anthropic API: /v1/messages)",
             f"Prêt en {fmt_minutes((time.time() - t0) / 60)}. API compatible OpenAI : http://127.0.0.1:{cfg['local_port']}/v1   (API Anthropic : /v1/messages)"))
        print(_(f"   Auto-stop after {cfg['idle_minutes']} min without use. Stop now: ia down", f"   Arrêt automatique après {cfg['idle_minutes']} min sans usage. Arrêter maintenant : ia down"))
        return dict(instance=iid, **choice)
    except BaseException as e:
        _clean_up(vast, iid, _("Interrupted", "Interrompu") if isinstance(e, KeyboardInterrupt) else _("Start failed", "Échec du démarrage"), sleep)
        raise
    finally:
        _restore_signals(old)


def _wait_running(vast, iid, sleep, poll):
    t = time.time()
    while time.time() - t < 900:   # a slow machine is not abandoned here: starting over costs more than waiting
        if state.stop_flag():
            raise IaError(_("Stop requested.", "Arrêt demandé."))
        d = vast.instance(iid) or {}
        port = ((d.get("ports") or {}).get("22/tcp") or [{}])[0].get("HostPort")
        st = d.get("actual_status")
        if st == "running" and port and d.get("public_ipaddr"):
            ip = str(d["public_ipaddr"]).split()[0]
            ok(_(f"Machine running: {ip}, SSH port {port}", f"Machine en marche : {ip}, port SSH {port}"))
            return ip, int(port)
        if st == "exited":
            raise SshDown(_("The machine stopped by itself.", "La machine s'est arrêtée toute seule."))
        info(_(f"state: {st}", f"état : {st}") + (f" ({str(d.get('status_msg') or '')[:70]})" if d.get("status_msg") else ""))
        sleep(poll)
    raise SshDown(_("Instance blocked for 15 min.", "Instance bloquée pendant 15 min."))


def _wait_ssh(remote, sleep):
    config.known_hosts_file().write_text("")   # new instance = new host key
    info(_(f"Waiting for SSH on {remote.ip}:{remote.port}…", f"Attente de SSH sur {remote.ip}:{remote.port}…"))
    for _i in range(90):
        _stop_if_asked()
        if remote.alive():
            ok("SSH")
            return
        sleep(2)
    raise SshDown(_("SSH unreachable after 3 min: next machine.", "SSH injoignable après 3 min : machine suivante."))


def _check_machine(remote, p, choice):
    info(_("Checking what the machine really delivers (RAM, VRAM, cores, disk…)…", "Contrôle de ce que la machine délivre vraiment (RAM, VRAM, cœurs, disque…)…"))
    bw = 1 if p["server"].get("ram_bandwidth_gbs") else 0
    for _i in range(60 if bw else 1):   # sysbench is installed by the boot script
        if not bw or remote.run("command -v sysbench >/dev/null")[0] == 0:
            break
        time.sleep(2)
    rc, out, _e = remote.script(machine.PROBE, env={"BW": bw}, timeout=240)
    good, crit = machine.evaluate(p, out)
    machine.show(crit)
    machine.log_check(p, choice, good, crit)
    if not good:
        raise NotConforming(_("Machine does not deliver what its offer said: another one.", "La machine ne délivre pas ce que l'offre annonçait : une autre."))
    ok(_("Machine conforms.", "Machine conforme."))


def _wait_download(remote, p, attempt, sleep):
    total = p["size_gb"] * 1e9
    max_rest = max(8, p["requirements"]["max_wait_min"] * 1.2) * 60
    deadline = time.time() + max(30, 3 * p["requirements"]["max_wait_min"]) * 60
    t_first = o_first = None
    verified = False
    i = 0
    while time.time() < deadline:
        _stop_if_asked()
        i += 1
        if remote.run("test -f /workspace/dl/OK")[0] == 0:
            ok(_("Model downloaded and verified (sha256).", "Modèle téléchargé et vérifié (sha256)."))
            return
        if remote.run("test -f /workspace/dl/FAIL")[0] == 0:
            raise IaError(_("Download failed (checksum or network). Log on the machine: /var/log/ia/download.log",
                                "Téléchargement en échec (empreinte ou réseau). Journal sur la machine : /var/log/ia/download.log"))
        rc, out, _e = remote.run("du -sc -B1 /workspace/models 2>/dev/null | tail -1 | cut -f1")
        o = int(out.strip()) if out.strip().isdigit() else 0
        now = time.time()
        if t_first is None and o > 1e8:
            t_first, o_first = now, o
        if t_first and not verified and now - t_first >= 40:
            speed = (o - o_first) / (now - t_first) + 1
            rest = (total - o) / speed
            info(_(f"real speed {speed / 1e6:.0f} MB/s, ~{rest / 60:.0f} min left", f"débit réel {speed / 1e6:.0f} Mo/s, reste ~{rest / 60:.0f} min"))
            if rest > max_rest and attempt == 1:   # one change of machine at most, and only if clearly slow
                raise TooSlow(_(f"Machine too slow (~{rest / 60:.0f} min left): another one.", f"Machine trop lente (~{rest / 60:.0f} min restantes) : une autre."))
            verified = True
        if i % 5 == 0:
            info(f"{o / 1e9:.0f} / {p['size_gb']:.0f} GB")
        sleep(3)
    raise IaError(_("Download not finished in time.", "Téléchargement non terminé dans le temps imparti."))


def _start_engine(remote, p, cfg, sleep):
    for _i in range(100):
        _stop_if_asked()
        if remote.run("test -f /workspace/dl/LLAMA_OK")[0] == 0:
            break
        if remote.run("test -f /workspace/dl/LLAMA_FAIL")[0] == 0:
            raise IaError(_(f"{p['engine']} could not be installed on the machine.", f"{p['engine']} n'a pas pu être installé sur la machine."))
        sleep(3)
    rc, out, _e = remote.run("nproc")
    nt = min(int(out.strip() or 8), 24) if out.strip().isdigit() else 8
    info(_(f"Starting the model server ({p['engine']}, context {p['server']['context']})…", f"Démarrage du serveur de modèle ({p['engine']}, contexte {p['server']['context']})…"))
    ollama = p["engine"] == "ollama"
    remote.run(bootgen.server_command(p, nt))
    proc = "ollama" if ollama else "llama-server"
    t = time.time()
    if ollama:
        _wait_up(remote, proc, f"curl -s -m 3 127.0.0.1:{bootgen.ENGINE_PORT}/api/version", '"version"', 120, sleep, _("Ollama did not start.", "Ollama n'a pas démarré."))
        remote.run("cat > /workspace/Modelfile", stdin=bootgen.modelfile(p))
        rc, out, _e = remote.run(bootgen.ollama_create(p), timeout=1800)
        if rc != 0:
            raise IaError(_("`ollama create` failed: ", "`ollama create` a échoué : ") + out[-300:])
        remote.run(f"curl -s -m 1500 127.0.0.1:{bootgen.ENGINE_PORT}/api/generate -d " + shlex.quote(json.dumps({"model": p["model"]["alias"], "keep_alive": -1})), timeout=1600)
        _wait_up(remote, proc, f"curl -s -m 3 127.0.0.1:{bootgen.ENGINE_PORT}/api/ps", f'"name":"{p["model"]["alias"]}', 300, sleep, _("The model did not load in VRAM.", "Le modèle ne s'est pas chargé en VRAM."))
    else:
        _wait_up(remote, proc, f"curl -s -m 3 127.0.0.1:{bootgen.ENGINE_PORT}/health", '"ok"', 1080, sleep, _("The model server did not answer within 18 min.", "Le serveur de modèle ne répond pas après 18 min."))
    ok(_(f"Model server ready (loaded in {time.time() - t:.0f}s).", f"Serveur de modèle prêt (chargé en {time.time() - t:.0f} s)."))
    remote.run("cat > /workspace/ia-nginx.conf", stdin=bootgen.NGINX_CONF)
    remote.run(bootgen.START_FACADE)


def _wait_up(remote, proc, probe, needle, limit_s, sleep, timeout_msg):
    t = time.time()
    while time.time() - t < limit_s:
        _stop_if_asked()
        rc, out, _e = remote.run(probe)
        if needle in out.replace(" ", ""):
            return
        if remote.run(f"pgrep -x {proc} >/dev/null")[0] != 0:
            tail = remote.run("tail -15 /var/log/ia/server.log")[1]
            raise IaError(_("The model server stopped. Last log lines:\n", "Le serveur de modèle s'est arrêté. Dernières lignes :\n") + tail)
        sleep(3)
    raise IaError(timeout_msg)


def _http(port, path, body=None, timeout=900):
    import urllib.request
    rq = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body else None,
                                {"content-type": "application/json", "anthropic-version": "2023-06-01", "x-api-key": "none"})
    t = time.time()
    with urllib.request.urlopen(rq, timeout=timeout) as r:
        return json.load(r), time.time() - t


def _tool_test(cfg, p):
    mode = p["server"]["tool_test"]
    if mode == "off":
        return
    info(_("Tool-call test on /v1/messages (coding assistants depend on it; can take a minute)…", "Test d'appel d'outil sur /v1/messages (les assistants de code en dépendent ; peut prendre une minute)…"))
    tools = [{"name": "get_weather", "description": "Current weather of a city.",
              "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}]
    try:
        m1 = [{"role": "user", "content": "What is the weather in Paris right now? Use the get_weather tool."}]
        r, _d = _http(cfg["local_port"], "/v1/messages", dict(model=p["model"]["alias"], max_tokens=4000, tools=tools, messages=m1))
        tu = [b for b in r.get("content", []) if b.get("type") == "tool_use"]
        if not tu or "paris" not in json.dumps(tu[0].get("input", {})).lower():
            raise ValueError("no tool_use block in the answer")
        m2 = m1 + [{"role": "assistant", "content": r["content"]},
                   {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tu[0]["id"], "content": "Clear sky, 14 °C."}]}]
        r2, _d = _http(cfg["local_port"], "/v1/messages", dict(model=p["model"]["alias"], max_tokens=4000, tools=tools, messages=m2))
        if "14" not in " ".join(b.get("text", "") for b in r2.get("content", []) if b.get("type") == "text"):
            raise ValueError("the tool result was not used in the final answer")
        ok(_("Tool calls work (call + result).", "Les appels d'outils fonctionnent (appel + résultat)."))
    except Exception as e:
        if mode == "require":
            raise IaError(_(f"Tool-call test failed: {e}", f"Test d'appel d'outil en échec : {e}"))
        warn(_(f"Tool-call test failed ({e}). The model answers, but coding assistants may not work with it.",
               f"Test d'appel d'outil en échec ({e}). Le modèle répond, mais les assistants de code risquent de ne pas fonctionner."))


def _measure(cfg, p, remote, choice, t0):
    import random
    info(_("Measuring speed (generation, 20 000-token prompt)…", "Mesure de la vitesse (génération, prompt de 20 000 tokens)…"))
    rnd = random.Random(12)
    words = "road file server code test data sea wind light bridge key network night table tree stone flow memory speed window clock garden paper motor signal map line".split()
    long = " ".join(rnd.choice(words) + str(rnd.randint(0, 99)) for _i in range(6500))
    res = {}
    try:
        r, d = _http(cfg["local_port"], "/v1/chat/completions", dict(model=p["model"]["alias"], max_tokens=300,
                     messages=[{"role": "user", "content": "Write about 250 words about the sea."}]), 1200)
        res["gen_tok_s"] = round((r.get("timings") or {}).get("predicted_per_second") or r["usage"]["completion_tokens"] / d, 1)
        r, d = _http(cfg["local_port"], "/v1/chat/completions", dict(model=p["model"]["alias"], max_tokens=8,
                     messages=[{"role": "user", "content": long + "\n\nSummarise in one word."}]), 1200)
        t = r.get("timings") or {}
        res.update(prompt_tokens=t.get("prompt_n") or r["usage"]["prompt_tokens"], prompt_s=round((t.get("prompt_ms") or d * 1000) / 1000, 1))
    except Exception as e:
        warn(f"measure: {e}")
    rc, out, _e = remote.run("nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits | head -1; free -b | awk '/Mem:/{print $3}'")
    lines = out.split("\n")
    try:
        mem = [x.strip() for x in lines[0].split(",")]
        res.update(vram_used_mib=int(mem[0]), vram_total_mib=int(mem[1]), ram_used_gb=round(int(lines[1]) / 1e9, 1))
    except (IndexError, ValueError):
        pass
    res.update(t=time.strftime("%F %T"), type="measure", profile=p["name"], machine=choice["machine"], gpu=choice["gpu"],
               price_usd_h=choice["price"], startup_s=int(time.time() - t0))
    state.log("measures.log", json.dumps(res))
    ok("measures: " + json.dumps(res))


def _start_watcher():
    """Detached watcher: checks every 2 minutes that the instance is still useful, and destroys it when it is not."""
    subprocess.Popen([sys.executable, "-m", "ia", "watch"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def down(vast=None, yes=False, everything=False):
    """Destroy ia's instance(s). Other instances of your Vast.ai account are left alone unless `everything`."""
    from .vast import Vast
    vast = vast or Vast()
    if yes:
        state.stop_flag(True)   # tells any `up` in progress to stop; cleared by the next `up`
    try:
        allinst = vast.instances()
    except Exception:
        state.stop_flag(True)
        raise
    insts = allinst if everything else state.own(allinst)
    foreign = len(allinst) - len(state.own(allinst))
    if not insts:
        state.stop_flag(True)
        tunnel.stop()
        state.clear_session()
        print(_("No ia machine on your account: nothing to destroy.", "Aucune machine ia sur le compte : rien à détruire."))
        if foreign:
            print(_(f"({foreign} other instance(s) of your Vast.ai account were left alone; `ia down --all` destroys them too.)",
                    f"({foreign} autre(s) instance(s) de ton compte Vast.ai laissée(s) intacte(s) ; `ia down --all` les détruit aussi.)"))
        return 0
    for i in insts:
        print(f"   {i['id']}  {str(i.get('gpu_name', '?')).replace(' ', '_')}  ${round(i.get('dph_total', 0), 3)}/h  {i.get('label') or '-'}")
    if not yes and not _ask(_("Destroy everything listed (the model and the disk of the machine are lost)?", "Tout détruire (le modèle et le disque de la machine sont perdus) ?")):
        return 1
    state.stop_flag(True)   # only once confirmed: answering "no" must not abort an `up` in progress
    known = [i["id"] for i in insts]
    try:
        for i in state.own(vast.instances()):   # `up` may have replaced its machine while the question was open
            if i["id"] not in known:
                insts.append(i)
    except Exception:   # list unavailable: destroy what we know about, the check below reports the rest
        pass
    for i in insts:
        vast.destroy(i["id"])
    tunnel.stop()
    state.clear_session()
    time.sleep(2)
    ids = {i["id"] for i in insts}
    left = [i for i in vast.instances() if i["id"] in ids]
    if left:
        if state.own(left):
            state.save_session(condemned=True)   # the guard keeps trying
            _start_watcher()
        err(_(f"{len(left)} instance(s) still listed: check https://cloud.vast.ai/instances/", f"{len(left)} instance(s) encore listée(s) : vérifie sur https://cloud.vast.ai/instances/"))
        return 2
    ok(_("Destroyed. Nothing is billed any more.", "Détruit. Plus rien n'est facturé."))
    return 0
