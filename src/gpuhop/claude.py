"""`gpuhop claude`: run Claude Code on YOUR machine, answered by the model you rented.
It uses its own configuration folder (your normal Claude Code settings and login are never read or changed) and strips
every Anthropic/Claude environment variable, so a real API key can never reach the rented machine."""
import os
import shutil
import sys
import urllib.parse

from . import config, profiles, state, tunnel
from .util import GpuhopError, _

SETTINGS = '{ "skipWebFetchPreflight": true, "permissions": { "deny": ["WebSearch"] } }\n'


def find_claude():
    c = shutil.which("claude")
    if not c:
        raise GpuhopError(_("Claude Code is not installed (`claude` not found). Install it first: https://docs.claude.com/claude-code",
                            "Claude Code n'est pas installé (`claude` introuvable). Installe-le d'abord : https://docs.claude.com/claude-code"))
    return c


def prepare(cfg, extra=(), model=None, auto_approve=False, url=None):
    """Returns (argv, env). Writes only inside <config dir>/claude.
    `url`: use a model reachable at that address (e.g. a port forwarded from your VPS) instead of this computer's own session."""
    p = None
    if url:
        u = urllib.parse.urlsplit(url)
        if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost") or u.username or u.password:
            raise GpuhopError(_("--url must point to this computer (http://127.0.0.1:PORT): never send your prompts to a remote address in clear text.",
                                "--url doit pointer vers cet ordinateur (http://127.0.0.1:PORT) : n'envoie jamais tes requêtes en clair vers une adresse distante."))
        base_url = url.rstrip("/")
    else:
        s = state.session()
        if not s.get("ready"):
            raise GpuhopError(_("No model is running here: start one with `gpuhop up` (or, if it runs on your VPS, use `--url http://127.0.0.1:8321`).",
                                "Aucun modèle en marche ici : lance `gpuhop up` (ou, s'il tourne sur ton VPS, utilise `--url http://127.0.0.1:8321`)."))
        p = profiles.get(s["profile"]) if s.get("profile") in profiles.load_all() else None
        if not tunnel.is_up():
            if not s.get("ip"):
                raise GpuhopError(_("The tunnel is closed and the machine is unknown: `gpuhop down` then `gpuhop up`.", "Le tunnel est fermé : `gpuhop down` puis `gpuhop up`."))
            tunnel.start(s["ip"], s["port"], cfg["local_port"])
        base_url = f"http://127.0.0.1:{cfg['local_port']}"
    alias = model or (p["model"]["alias"] if p else "gpuhop")
    context = str(p["server"]["context"]) if p else "65536"
    conf = config.config_dir() / "claude"
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "settings.json").write_text(SETTINGS)
    if not (conf / ".claude.json").exists():
        (conf / ".claude.json").write_text('{"hasCompletedOnboarding": true}\n')
    argv = [find_claude(), "--model", alias]
    if cfg.get("search_url"):
        import json
        (conf / "mcp.json").write_text(json.dumps({"mcpServers": {"web-search": {
            "command": sys.executable, "args": ["-I", "-m", "gpuhop", "mcp-search"],
            "env": {"GPUHOP_SEARCH_URL": cfg["search_url"]}}}}))
        argv += ["--mcp-config", str(conf / "mcp.json")]
    if auto_approve:
        argv.append("--dangerously-skip-permissions")
    argv += list(extra)
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith(("ANTHROPIC_", "CLAUDE_", "AWS_BEARER", "CLOUD_ML")) or k in ("AI_AGENT",))}
    env.update(
        CLAUDE_CONFIG_DIR=str(conf), ANTHROPIC_BASE_URL=base_url, ANTHROPIC_AUTH_TOKEN="none",
        ANTHROPIC_API_KEY="", ANTHROPIC_DEFAULT_HAIKU_MODEL=alias, ANTHROPIC_DEFAULT_SONNET_MODEL=alias,
        ANTHROPIC_DEFAULT_OPUS_MODEL=alias, CLAUDE_CODE_SUBAGENT_MODEL=alias,
        CLAUDE_CODE_MAX_CONTEXT_TOKENS=context, CLAUDE_CODE_AUTO_COMPACT_WINDOW=context, API_TIMEOUT_MS="1800000",
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_TELEMETRY="1", DISABLE_ERROR_REPORTING="1", DISABLE_AUTOUPDATER="1")
    return argv, env
