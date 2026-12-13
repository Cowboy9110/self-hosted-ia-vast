"""Profiles: a profile is a small TOML file that says which model to run and what machine it needs.
Shipped profiles live in gpuhop/profiles/; yours go in <config dir>/profiles/ (same name = yours wins)."""
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

from . import config
from .util import GpuhopError, _

REQUIRED_FILE_KEYS = ("url", "sha256", "size_gb")


def _dirs():
    return [Path(__file__).parent / "profiles", config.config_dir() / "profiles"]


def _validate(name, p):
    def bad(msg):
        raise GpuhopError(_(f"Profile '{name}': {msg}", f"Profil « {name} » : {msg}"))
    for k in ("description", "model", "requirements"):
        if k not in p:
            bad(_(f"missing section/key '{k}'", f"clé ou section « {k} » manquante"))
    m = p["model"]
    if not m.get("files") or not m.get("main"):
        bad(_("[model] needs `files` and `main`", "[model] doit avoir `files` et `main`"))
    for f in m["files"]:
        for k in REQUIRED_FILE_KEYS:
            if k not in f:
                bad(_(f"every file needs `{k}`", f"chaque fichier doit avoir `{k}`"))
        if not str(f["url"]).startswith("https://"):
            bad(_("file URLs must be https://", "les URL doivent être en https://"))
        if len(str(f["sha256"])) != 64:
            bad(_("`sha256` must be the 64-hex checksum of the file", "`sha256` doit être l'empreinte (64 hex) du fichier"))
    if m["main"] not in [Path(f["url"]).name for f in m["files"]]:
        bad(_("`main` must be the file name of one of the files", "`main` doit être le nom de l'un des fichiers"))
    r = p["requirements"]
    for k in ("gpu_ram_gb", "disk_gb"):
        if k not in r:
            bad(_(f"[requirements] needs `{k}`", f"[requirements] doit avoir `{k}`"))
    return p


def _with_defaults(name, p):
    p = dict(p)
    p["name"] = name
    p.setdefault("engine", "llama.cpp")
    r = dict(cpu_ram_gb=0, cores=4, pcie=0, inet_mbps=500, cuda="12.8", max_wait_min=10, gpu_mem_bw=0,
             server_cpu=False, gpus=[])
    r.update(p["requirements"])
    p["requirements"] = r
    s = dict(context=32768, fit=False, args=[], tool_test="warn", ram_bandwidth_gbs=0)
    s.update(p.get("server", {}))
    p["server"] = s
    p["size_gb"] = round(sum(float(f["size_gb"]) for f in p["model"]["files"]), 1)
    p["model"].setdefault("alias", "gpuhop")
    p.setdefault("gate_download", p["size_gb"] >= 60)   # big models: no download before the machine has been verified
    return p


def load_all():
    found = {}
    for d in _dirs():
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.toml")):
            try:
                with open(f, "rb") as fh:
                    raw = tomllib.load(fh)
                found[f.stem] = _with_defaults(f.stem, _validate(f.stem, raw))
            except GpuhopError:
                raise
            except Exception as e:
                raise GpuhopError(_(f"Cannot read profile {f}: {e}", f"Profil illisible {f} : {e}"))
    return found


def get(name):
    allp = load_all()
    if name not in allp:
        raise GpuhopError(_(f"Unknown profile '{name}'. Available: {', '.join(sorted(allp)) or 'none'}",
                            f"Profil inconnu « {name} ». Disponibles : {', '.join(sorted(allp)) or 'aucun'}"))
    return allp[name]


def source_text(name):
    """The raw TOML text of a profile (yours first, then the shipped one)."""
    for d in reversed(_dirs()):
        f = d / f"{name}.toml"
        if f.exists():
            return f.read_text()
    raise GpuhopError(_(f"No profile named '{name}' (see `gpuhop profiles`).", f"Aucun profil nommé « {name} » (voir `gpuhop profiles`)."))
