"""Command-line interface. `gpuhop` with no argument shows the state and what to do next."""
import argparse
import getpass
import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import __version__, config, guard, profiles, session, state, tunnel
from .util import GpuhopError, _, err, fmt_minutes, info, ok, paint, run, set_language, warn


def _cfg():
    cfg = config.load()
    set_language(os.environ.get("GPUHOP_LANG") or (cfg["language"] if cfg["language"] != "auto" else (os.environ.get("LANG") or "en")))
    return cfg


def _vast():
    from .vast import Vast
    return Vast()


def _need_init():
    if not config.config_file().exists():
        raise GpuhopError(_("Not set up yet: run `gpuhop init` (one minute).", "Pas encore configuré : lance `gpuhop init` (une minute)."))


# ---------------------------------------------------------------- init
def cmd_init(a):
    cfg = config.load()
    set_language(a.lang or os.environ.get("LANG") or "en")
    print(_("\ngpuhop setup — you need a Vast.ai account with some credit (https://cloud.vast.ai/).\n",
            "\nConfiguration de gpuhop — il te faut un compte Vast.ai avec un peu de crédit (https://cloud.vast.ai/).\n"))
    for tool in ("ssh", "ssh-keygen"):
        if not shutil.which(tool):
            raise GpuhopError(_(f"`{tool}` is missing: install the OpenSSH client first.", f"`{tool}` est absent : installe d'abord le client OpenSSH."))
    config.ensure_dirs()
    # 1. API key
    key = None
    if a.api_key_stdin:
        key = sys.stdin.readline().strip()
    elif config.read_api_key():
        ok(_("A Vast.ai API key is already available (environment or file): keeping it.", "Une clé API Vast.ai est déjà disponible (environnement ou fichier) : conservée."))
    else:
        print(_("Create a key at https://cloud.vast.ai/account/ → 'API Keys', then paste it here (nothing is displayed).",
                "Crée une clé sur https://cloud.vast.ai/account/ → « API Keys », puis colle-la ici (rien ne s'affiche)."))
        key = getpass.getpass(_("API key: ", "Clé API : ")).strip()
    if key:
        config.write_api_key(key)
        ok(_(f"Key stored in {config.key_file()} (readable by you only).", f"Clé enregistrée dans {config.key_file()} (lisible par toi seul)."))
    vast = _vast()
    who = vast.whoami()
    if not who:
        raise GpuhopError(_("Vast.ai rejected the key (or cannot be reached). Check it and run `gpuhop init` again.",
                            "Vast.ai a refusé la clé (ou est injoignable). Vérifie-la et relance `gpuhop init`."))
    ok(_(f"Connected to Vast.ai. Credit: ${float(who.get('credit', 0)):.2f}", f"Connecté à Vast.ai. Crédit : {float(who.get('credit', 0)):.2f} $"))
    # 2. budget
    if a.max_price is not None:
        cfg["max_price_per_hour"] = a.max_price
    elif sys.stdin.isatty():
        v = input(_(f"Maximum price per hour you accept to pay [{cfg['max_price_per_hour']}] (in {cfg['currency']}): ",
                    f"Prix horaire maximum que tu acceptes [{cfg['max_price_per_hour']}] (en {cfg['currency']}) : ")).strip()
        if v:
            try:
                cfg["max_price_per_hour"] = float(v.replace(",", "."))
            except ValueError:
                raise GpuhopError(_("Not a number.", "Ce n'est pas un nombre."))
    if a.currency:
        cfg["currency"] = a.currency.upper()
    if a.lang:
        cfg["language"] = a.lang
    config.save(cfg)
    ok(_(f"Price cap: {cfg['max_price_per_hour']} {cfg['currency']}/h (all-in). Auto-stop after {cfg['idle_minutes']} min idle.",
         f"Plafond : {cfg['max_price_per_hour']} {cfg['currency']}/h (tout compris). Arrêt auto après {cfg['idle_minutes']} min d'inactivité."))
    # 3. a dedicated SSH key
    kf = config.ssh_key_file()
    if not kf.exists():
        rc, out, e = run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "gpuhop", "-f", str(kf)])
        if rc != 0:
            raise GpuhopError(_("Could not create the SSH key: ", "Impossible de créer la clé SSH : ") + e.strip())
        os.chmod(kf, 0o600)
        ok(_(f"Dedicated SSH key created ({kf}).", f"Clé SSH dédiée créée ({kf})."))
    done, msg = vast.register_ssh_key(Path(str(kf) + ".pub").read_text())
    if done or "already" in msg.lower() or "exist" in msg.lower():
        ok(_("SSH key registered on your Vast.ai account.", "Clé SSH enregistrée sur ton compte Vast.ai."))
    else:
        warn(_("Could not register the SSH key automatically: ", "Enregistrement automatique de la clé SSH impossible : ") + msg[:150]
             + _(f"\n   Add the content of {kf}.pub at https://cloud.vast.ai/manage-keys/", f"\n   Ajoute le contenu de {kf}.pub sur https://cloud.vast.ai/manage-keys/"))
    print(_("\nAll set. Next:  gpuhop up   (a menu shows the profiles with the price and the wait)\n",
            "\nTout est prêt. Ensuite :  gpuhop up   (un menu montre les profils avec le prix et l'attente)\n"))
    print(_("Tip for a server/VPS: `gpuhop install-timer` adds a safety net that stops a forgotten machine even after a reboot.\n",
            "Conseil pour un serveur/VPS : `gpuhop install-timer` ajoute un filet de sécurité qui coupe une machine oubliée, même après un redémarrage.\n"))


# ---------------------------------------------------------------- doctor
def cmd_doctor(a):
    bad = 0

    def line(good, text, hint=""):
        nonlocal bad
        if good:
            ok(text)
        else:
            bad += 1
            err(text + (f"\n     → {hint}" if hint else ""))
    line(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]}", "Python 3.9+ required")
    line(bool(shutil.which("ssh")), "ssh", _("install the OpenSSH client", "installe le client OpenSSH"))
    line(sys.platform != "win32", _("Linux/macOS (on Windows use WSL)", "Linux/macOS (sous Windows, utilise WSL)"))
    line(config.config_file().exists(), _("configuration present", "configuration présente"), "gpuhop init")
    cfg = _cfg()
    try:
        k = config.read_api_key()
        line(True, _("API key found", "clé API trouvée") if k else _("no API key of ours (the Vast CLI's own key will be used)", "pas de clé propre (la clé de la CLI Vast sera utilisée)"))
    except GpuhopError as e:
        line(False, str(e))
    try:
        v = _vast()
        who = v.whoami()
        line(bool(who), _("Vast.ai answers and accepts the key", "Vast.ai répond et accepte la clé"), "gpuhop init")
        line(float((who or {}).get("credit", 0)) > 1, _("credit on the account", "crédit sur le compte"), _("add credit on cloud.vast.ai", "ajoute du crédit sur cloud.vast.ai"))
        n = len(state.own(v.instances()))
        line(n == 0, _(f"no gpuhop machine running ({n})", f"aucune machine gpuhop en cours ({n})"), "gpuhop status")
    except GpuhopError as e:
        line(False, str(e))
    line(config.ssh_key_file().exists(), _("dedicated SSH key", "clé SSH dédiée"), "gpuhop init")
    try:
        line(len(profiles.load_all()) > 0, _("profiles load", "les profils se chargent"))
    except GpuhopError as e:
        line(False, str(e))
    line(tunnel.port_free(cfg["local_port"]) or tunnel.is_up(), _(f"local port {cfg['local_port']} is free", f"le port local {cfg['local_port']} est libre"),
         _("change local_port in the config", "change local_port dans la config"))
    print()
    print(_("Everything is fine." if not bad else f"{bad} problem(s) to fix.", "Tout va bien." if not bad else f"{bad} problème(s) à corriger."))
    return 1 if bad else 0


# ---------------------------------------------------------------- profiles / estimate
def cmd_profiles(a):
    for n, p in sorted(profiles.load_all().items()):
        r = p["requirements"]
        print(f"{paint(1, n):<22} {p['description']}")
        print(f"   {_('needs', 'demande')}: GPU {r['gpu_ram_gb']} GB, RAM {r['cpu_ram_gb'] or '-'} GB, {_('disk', 'disque')} {r['disk_gb']} GB · "
              f"{_('download', 'téléchargement')} {p['size_gb']} GB · {_('context', 'contexte')} {p['server']['context']}")
    print(_("\nYour own profiles: put a .toml file in ", "\nTes propres profils : dépose un fichier .toml dans ") + str(config.config_dir() / "profiles") + "  (docs/PROFILES.md)")


def _est_line(vast, cfg, name):
    p = profiles.get(name)
    c, n, cap = session.estimate(vast, cfg, p)
    if not c:
        return None, _("no machine under your cap right now", "aucune machine sous ton plafond pour le moment")
    return c, _(f"~{fmt_minutes(c['total_min'])} wait, ${c['price']}/h ({c['gpu'].replace('_', ' ')})",
                f"~{fmt_minutes(c['total_min'])} d'attente, {c['price']} $/h ({c['gpu'].replace('_', ' ')})")


def cmd_estimate(a):
    _need_init()
    cfg = _cfg()
    vast = _vast()
    for n in ([a.profile] if a.profile else sorted(profiles.load_all())):
        print(f"{n:<22} {_est_line(vast, cfg, n)[1]}")


# ---------------------------------------------------------------- up / down / status
def cmd_up(a):
    _need_init()
    cfg = _cfg()
    if a.max_price is not None:
        if a.max_price > cfg["max_price_per_hour"]:
            raise GpuhopError(_(f"--max-price cannot exceed the cap in your config ({cfg['max_price_per_hour']}). Edit {config.config_file()} to change the cap.",
                                f"--max-price ne peut pas dépasser le plafond de ta config ({cfg['max_price_per_hour']}). Modifie {config.config_file()} pour le changer."))
        cfg["max_price_per_hour"] = a.max_price
    name = a.profile
    if not name:
        vast = _vast()
        names = sorted(profiles.load_all())
        print(_("Which profile?\n", "Quel profil ?\n"))
        for i, n in enumerate(names, 1):
            print(f"  {i}) {paint(1, n):<14} {profiles.get(n)['description']}\n     {_est_line(vast, cfg, n)[1]}")
        try:
            k = input(_("\nNumber (Enter to cancel): ", "\nNuméro (Entrée pour annuler) : ")).strip()
        except EOFError:
            k = ""
        if not k.isdigit() or not 1 <= int(k) <= len(names):
            return 0
        name = names[int(k) - 1]
    r = session.up(cfg, name, yes=a.yes, measure=a.measure)
    return 0 if r is not None or not a.yes else 1


def cmd_down(a):
    _cfg()
    return session.down(yes=a.yes, everything=a.all)


def cmd_status(a):
    cfg = _cfg()
    if not config.config_file().exists():
        print(_("Not set up yet. Run: gpuhop init", "Pas encore configuré. Lance : gpuhop init"))
        return 0
    vast = _vast()
    all_inst = vast.instances()
    insts = state.own(all_inst)
    foreign = len(all_inst) - len(insts)
    if foreign:
        print(_(f"({foreign} other instance(s) on your Vast.ai account are not managed by gpuhop.)", f"({foreign} autre(s) instance(s) de ton compte Vast.ai ne sont pas gérées par gpuhop.)"))
    if not insts:
        print(_("No machine rented: nothing is billed.  Start one with: gpuhop up", "Aucune machine louée : rien n'est facturé.  Pour en lancer une : gpuhop up"))
        return 0
    sess = state.session()
    for i in insts:
        h = (time.time() - (i.get("start_date") or time.time())) / 3600
        p = i.get("dph_total", 0)
        print(f"{paint(1, str(i['id']))}  {i.get('gpu_name', '?')}  {i.get('actual_status')}  ${round(p, 3)}/h  "
              + _(f"running {h:.1f} h, about ${h * p:.2f} so far", f"depuis {h:.1f} h, environ {h * p:.2f} $ jusqu'ici") + f"  [{i.get('label') or '-'}]")
    up = tunnel.is_up()
    print(_("tunnel: ", "tunnel : ") + (_(f"open → http://127.0.0.1:{cfg['local_port']}/v1", f"ouvert → http://127.0.0.1:{cfg['local_port']}/v1") if up else _("closed", "fermé")))
    alive = guard.watcher_alive()
    print(_("auto-stop watcher: ", "surveillant d'arrêt auto : ") + (_("running", "actif") if alive else paint(31, _("NOT running — run `gpuhop watch &` or `gpuhop install-timer`", "ABSENT — lance `gpuhop watch &` ou `gpuhop install-timer`"))))
    try:
        print(_("guard says: ", "la garde dit : ") + guard.check(cfg, vast, dry_run=True))
    except Exception:
        pass
    return 0


def cmd_guard(a):
    cfg = _cfg()
    r = guard.check(cfg, _vast(), dry_run=a.dry_run)
    print(r)
    return 0


def cmd_watch(a):
    cfg = _cfg()
    guard.watch(cfg, _vast(), every=a.every)
    return 0


def cmd_install_timer(a):
    exe = f"{sys.executable} -m gpuhop"
    if shutil.which("systemctl"):
        d = Path.home() / ".config" / "systemd" / "user"
        d.mkdir(parents=True, exist_ok=True)
        (d / "gpuhop-guard.service").write_text(f"[Unit]\nDescription=gpuhop idle guard\n\n[Service]\nType=oneshot\nExecStart={exe} guard\n")
        (d / "gpuhop-guard.timer").write_text("[Unit]\nDescription=gpuhop idle guard every 2 minutes\n\n[Timer]\nOnBootSec=2min\nOnUnitActiveSec=2min\n\n[Install]\nWantedBy=timers.target\n")
        run(["systemctl", "--user", "daemon-reload"])
        rc, _o, e = run(["systemctl", "--user", "enable", "--now", "gpuhop-guard.timer"])
        if rc == 0:
            ok(_("Safety timer installed (every 2 minutes).", "Minuteur de sécurité installé (toutes les 2 minutes)."))
            print(_("On a server, also run once:  loginctl enable-linger $USER   (so it keeps running when you are logged out)",
                    "Sur un serveur, lance aussi une fois :  loginctl enable-linger $USER   (pour qu'il tourne même déconnecté)"))
            return 0
        warn(e.strip())
    print(_("Add this line to your crontab (crontab -e):", "Ajoute cette ligne à ta crontab (crontab -e) :"))
    print(f"*/2 * * * * {exe} guard >/dev/null 2>&1")
    return 0


def cmd_report(a):
    sd = config.state_dir()
    for fname, title in (("measures.log", _("MEASURES", "MESURES")), ("machines.log", _("MACHINES TRIED", "MACHINES ESSAYÉES"))):
        print(f"=== {title} ===")
        f = sd / fname
        rows = []
        if f.exists():
            rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()][-a.last:]
        for m in rows:
            if m.get("type") == "check":
                bad = [f"{c['criterion']} {c['value']} (need {c['need']})" for c in m["criteria"] if not c["ok"]]
                print(f"{m['t']}  {m['profile']:<12} machine {m['machine']} {m['gpu']} ${m['price_usd_h']}/h : "
                      + ("ACCEPTED" if m["accepted"] else "REJECTED → " + "; ".join(bad)))
            else:
                print(f"{m['t']}  {m['profile']:<12} {m['gpu']} ${m['price_usd_h']}/h  startup {m.get('startup_s', '?')} s · "
                      f"{m.get('gen_tok_s', '?')} tok/s · prompt {m.get('prompt_tokens', '?')} tok in {m.get('prompt_s', '?')} s · "
                      f"VRAM {m.get('vram_used_mib', '?')}/{m.get('vram_total_mib', '?')} MiB · RAM {m.get('ram_used_gb', '?')} GB")
        print()
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="gpuhop", description=_("Rent a cloud GPU only while you use it.", "Loue un GPU dans le cloud seulement le temps de t'en servir."))
    ap.add_argument("--version", action="version", version=f"gpuhop {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("init", help="first-time setup"); p.add_argument("--api-key-stdin", action="store_true")
    p.add_argument("--max-price", type=float); p.add_argument("--currency"); p.add_argument("--lang"); p.set_defaults(fn=cmd_init)
    sub.add_parser("doctor", help="check that everything is in place").set_defaults(fn=cmd_doctor)
    sub.add_parser("profiles", help="list the profiles").set_defaults(fn=cmd_profiles)
    p = sub.add_parser("estimate", help="price and wait for each profile, right now (rents nothing)"); p.add_argument("profile", nargs="?"); p.set_defaults(fn=cmd_estimate)
    p = sub.add_parser("up", help="rent a machine and load a model")
    p.add_argument("profile", nargs="?"); p.add_argument("-y", "--yes", action="store_true"); p.add_argument("--max-price", type=float)
    p.add_argument("--measure", action="store_true", help="also measure tokens/s and a 20 000-token prompt"); p.set_defaults(fn=cmd_up)
    p = sub.add_parser("down", help="destroy gpuhop's machine, stop billing"); p.add_argument("-y", "--yes", action="store_true")
    p.add_argument("--all", action="store_true", help="also destroy instances of your account that gpuhop did not create"); p.set_defaults(fn=cmd_down)
    sub.add_parser("status", help="what is running, what it costs").set_defaults(fn=cmd_status)
    p = sub.add_parser("guard", help="one idle check (for cron/systemd)"); p.add_argument("--dry-run", action="store_true"); p.set_defaults(fn=cmd_guard)
    p = sub.add_parser("watch", help="idle watcher loop (started by `up`)"); p.add_argument("--every", type=int, default=120); p.set_defaults(fn=cmd_watch)
    sub.add_parser("install-timer", help="safety net that survives reboots (systemd user timer or cron)").set_defaults(fn=cmd_install_timer)
    p = sub.add_parser("report", help="measures and machine checks"); p.add_argument("--last", type=int, default=8); p.set_defaults(fn=cmd_report)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if not a.cmd:
            return sys.exit(cmd_status(a) if config.config_file().exists() else cmd_init(ap.parse_args(["init"])))
        sys.exit(a.fn(a) or 0)
    except GpuhopError as e:
        err(str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        print()
        sys.exit(130)
