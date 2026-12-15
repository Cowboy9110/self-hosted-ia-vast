"""Thin wrapper around the official `vastai` command-line tool (installed together with ia).

Why the CLI and not raw HTTP: its query language and output are the ones Vast documents and keeps stable.
Two privacy details handled here: the API key is passed through the environment (never on the command line, where
`ps` would show it), and the variables that make the CLI announce which AI coding tool launched it in its
User-Agent are removed from the child environment."""
import json
import os
import shutil
import sys
from pathlib import Path

from . import config
from .util import IaError, _, run


# Variables that AI coding tools set in the processes they start. The Vast CLI puts the tool's name in its User-Agent;
# we remove them so that nothing about how ia was launched leaves the machine. The CLI's own registry is used too
# when it can be found; this list is the fallback.
_AGENT_VARS = ("AI_AGENT", "CLAUDECODE", "CLAUDE_CODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_SANDBOX", "CODEX_CI", "CURSOR_AGENT",
               "GEMINI_CLI", "OPENCODE", "AIDER", "CLINE", "GOOSE_TERMINAL", "AMP_HOME", "KIMI_CODE")


def _scrubbed_env():
    env = dict(os.environ)
    names = set(_AGENT_VARS)
    try:
        import importlib.util
        spec = importlib.util.find_spec("vastai")
        if spec and spec.origin:
            reg = json.loads((Path(spec.origin).parent / "agent_harnesses.json").read_text())
            for h in reg.get("harnesses", []):
                names.update(h.get("env", {}))
    except Exception:
        pass
    for n in names:
        env.pop(n, None)
    key = config.read_api_key()
    if key:
        env["VAST_API_KEY"] = key
    return env


def find_cli():
    """The `vastai` installed next to ia (the version it was tested with) first, then the one on PATH."""
    here = Path(sys.executable).parent / "vastai"
    for cand in (str(here) if here.exists() else None, shutil.which("vastai")):
        if cand:
            return cand
    raise IaError(_("The `vastai` tool is missing. Reinstall with: pipx install --force git+https://github.com/Cowboy9110/self-hosted-ia-vast",
                        "L'outil `vastai` est introuvable. Réinstalle avec : pipx install --force git+https://github.com/Cowboy9110/self-hosted-ia-vast"))


class Vast:
    """All the calls ia makes to Vast.ai. Tests replace this class with a fake."""

    def __init__(self):
        self.cli = find_cli()
        self.env = _scrubbed_env()

    def _json(self, args, timeout=90):
        rc, out, err = run([self.cli, *args, "--raw"], timeout=timeout, env=self.env)
        if rc != 0 and not out.strip():
            raise IaError(_("Vast.ai error: ", "Erreur Vast.ai : ") + (err.strip().splitlines() or ["?"])[-1][:200])
        try:
            return json.loads(out)
        except ValueError:
            raise IaError(_("Unexpected answer from Vast.ai: ", "Réponse inattendue de Vast.ai : ") + out.strip()[:200])

    def search(self, query, storage_gb):
        return self._json(["search", "offers", query, "--storage", str(storage_gb), "-o", "dph_total"])

    def instances(self):
        return self._json(["show", "instances"])

    def instance(self, iid):
        d = self._json(["show", "instance", str(iid)])
        return d[0] if isinstance(d, list) and d else d

    def create(self, offer_id, image, disk_gb, label, env, onstart):
        rc, out, err = run([self.cli, "create", "instance", str(offer_id), "--image", image, "--disk", str(disk_gb), "--ssh",
                            "--direct", "--label", label, "--env", env, "--onstart-cmd", onstart, "--raw"],
                           timeout=120, env=self.env)
        try:
            return int(json.loads(out)["new_contract"])
        except Exception:
            return None   # the caller tries the next machine

    def destroy(self, iid):
        rc, _o, _e = run([self.cli, "destroy", "instance", str(iid), "-y"], timeout=60, env=self.env)
        if rc != 0:
            rc, _o, _e = run([self.cli, "destroy", "instance", str(iid)], timeout=60, env=self.env)
        return rc == 0

    def register_ssh_key(self, pub_text):
        rc, out, err = run([self.cli, "create", "ssh-key", pub_text.strip(), "-y"], timeout=60, env=self.env)
        return rc == 0, (out + err).strip()

    def whoami(self):
        rc, out, err = run([self.cli, "show", "user", "--raw"], timeout=40, env=self.env)
        try:
            return json.loads(out)
        except ValueError:
            return None
