"""Small helpers shared by every module: messages in two languages, colours, strict parsing, subprocess."""
import os
import re
import subprocess
import sys

_LANG = None


def set_language(code):
    global _LANG
    _LANG = "fr" if str(code or "").lower().startswith("fr") else "en"


def language():
    global _LANG
    if _LANG is None:
        set_language(os.environ.get("GPUHOP_LANG") or os.environ.get("LC_ALL") or os.environ.get("LANG") or "en")
    return _LANG


def _(en, fr=None):
    """Return the message in the active language (English when there is no translation)."""
    return fr if (fr is not None and language() == "fr") else en


def _tty():
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if _tty() else text


def _say(mark, msg, stream):
    try:
        print(mark, msg, file=stream, flush=True)
    except (OSError, ValueError):   # the terminal was closed: never let a message stop a destruction
        pass


def ok(msg):
    _say(paint(32, "✔"), msg, sys.stdout)


def info(msg):
    _say("…", msg, sys.stdout)


def warn(msg):
    _say(paint(33, "!"), msg, sys.stderr)


def err(msg):
    _say(paint(31, "✘"), msg, sys.stderr)


class GpuhopError(Exception):
    """An error whose message is meant to be shown to the user as is (no traceback)."""


# The rented machine is presumed hostile: anything it prints is parsed with this strict grammar and never
# evaluated, never interpolated into a shell command and never used as a file name.
_PROBE_LINE = re.compile(r"([a-z_]+)=([A-Za-z0-9 ._:/+-]*)\s*")


def parse_probe(text):
    out = {}
    for line in text.splitlines():
        m = _PROBE_LINE.fullmatch(line)
        if m:
            out[m[1]] = m[2].strip()
    return out


def num(d, key, default=0.0):
    try:
        return float(d.get(key, ""))
    except (TypeError, ValueError):
        return default


def run(cmd, *, input=None, timeout=60, env=None):
    """Run a command, never through a shell. Returns (returncode, stdout, stderr)."""
    try:
        r = subprocess.run(cmd, input=input, capture_output=True, text=True, timeout=timeout, env=env)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except FileNotFoundError as e:
        return 127, "", str(e)


def fmt_minutes(m):
    m = int(round(m))
    return f"{m} min" if m < 90 else f"{m // 60} h {m % 60:02d}"
