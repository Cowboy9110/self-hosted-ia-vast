"""Configuration, paths and the money guard-rails.

Nothing secret lives in config.toml. The Vast.ai API key is read, in this order, from the VAST_API_KEY environment
variable, from <config dir>/api_key (mode 600), or from the Vast CLI's own key file if the user already uses it."""
import os
import re
import stat
import urllib.request
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

from .util import GpuhopError, _

DEFAULTS = {
    "language": "auto",          # auto | en | fr
    "currency": "USD",           # USD | EUR (EUR is converted with the ECB rate)
    "max_price_per_hour": 0.80,  # HARD cap, all-in (GPU + disk), in `currency`
    "max_session_hours": 12,     # an instance is destroyed after this many hours, whatever happens
    "idle_minutes": 15,          # destroyed after this long without any activity (and no GPU work)
    "local_port": 8321,          # where the model appears on this machine (127.0.0.1 only)
    "llama_cpp_tag": "b13171",   # pinned llama.cpp release used on the rented machine
    "ollama_tag": "v0.40.21",    # pinned Ollama release (profiles with engine = "ollama")
    "default_profile": "",       # profile started by a bare `gpuhop up` (empty = ask)
    "search_url": "",            # your SearXNG address, enables web search in `gpuhop claude` (e.g. http://127.0.0.1:8890)
}


def home():
    return Path(os.environ.get("GPUHOP_HOME") or "")


def config_dir():
    if os.environ.get("GPUHOP_HOME"):
        return home() / "config"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "gpuhop"


def state_dir():
    if os.environ.get("GPUHOP_HOME"):
        return home() / "state"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "gpuhop"


def ensure_dirs():
    for d in (config_dir(), state_dir()):
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)


def config_file():
    return config_dir() / "config.toml"


def key_file():
    return config_dir() / "api_key"


def ssh_key_file():
    return config_dir() / "id_ed25519"


def known_hosts_file():
    return state_dir() / "known_hosts"


def load():
    cfg = dict(DEFAULTS)
    f = config_file()
    if f.exists():
        try:
            with open(f, "rb") as fh:
                cfg.update(tomllib.load(fh))
        except Exception as e:  # corrupted file: say it clearly instead of a traceback
            raise GpuhopError(_(f"{f} is not valid TOML ({e}).", f"{f} n'est pas un TOML valide ({e})."))
    cfg["max_price_per_hour"] = float(cfg["max_price_per_hour"])
    return cfg


def save(cfg):
    ensure_dirs()
    lines = ["# gpuhop configuration (no secret in this file; the API key is in the `api_key` file next to it)"]
    for k in DEFAULTS:
        v = cfg[k]
        lines.append(f'{k} = "{v}"' if isinstance(v, str) else f"{k} = {v}")
    f = config_file()
    f.write_text("\n".join(lines) + "\n")
    os.chmod(f, 0o600)


def read_api_key():
    """Returns the key, or None (the Vast CLI then falls back to its own key file)."""
    k = os.environ.get("VAST_API_KEY", "").strip()
    if k:
        return k
    f = key_file()
    if f.exists():
        mode = stat.S_IMODE(f.stat().st_mode)
        if mode & 0o077:
            raise GpuhopError(_(f"{f} is readable by other users (mode {oct(mode)}). Fix it: chmod 600 {f}",
                                f"{f} est lisible par d'autres utilisateurs (mode {oct(mode)}). Corrige : chmod 600 {f}"))
        return f.read_text().strip() or None
    return None


def write_api_key(key):
    ensure_dirs()
    f = key_file()
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # created 600: never readable, not even for a moment
    with os.fdopen(fd, "w") as fh:
        fh.write(key.strip() + "\n")


def usd_per_eur():
    """ECB reference rate (1 EUR = x USD). 1.0 if unreachable: the cap is then slightly generous only if the euro is
    weaker than the dollar, and prudent otherwise; the user can always lower it."""
    try:
        with urllib.request.urlopen("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", timeout=8) as r:
            m = re.search(r"currency='USD' rate='([0-9.]+)'", r.read().decode())
            if m:
                return float(m[1])
    except Exception:
        pass
    return 1.0


def price_cap_usd(cfg):
    """The hourly cap converted to the currency Vast bills in (USD)."""
    cap = float(cfg["max_price_per_hour"])
    if str(cfg["currency"]).upper() == "EUR":
        cap = cap * usd_per_eur()
    return int(cap * 1000) / 1000   # rounded DOWN: never above what the user wrote
