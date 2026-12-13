#!/bin/sh
# gpuhop installer: needs python3 (>= 3.9) and ssh. Installs with pipx when available, otherwise in its own virtualenv.
set -eu
REPO="${GPUHOP_REPO:-git+https://github.com/Cowboy9110/self-hosted-ia-vast}"
command -v ssh >/dev/null 2>&1 || { echo "The OpenSSH client (ssh) is missing: install it first." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 is missing." >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9 or newer is required." >&2; exit 1; }
if command -v pipx >/dev/null 2>&1; then
  pipx install --force "$REPO"
else
  V="${XDG_DATA_HOME:-$HOME/.local/share}/gpuhop/venv"
  python3 -m venv "$V" || { echo "Cannot create a virtualenv (on Debian/Ubuntu: apt install python3-venv)." >&2; exit 1; }
  "$V/bin/pip" install --quiet --upgrade pip
  "$V/bin/pip" install --quiet "$REPO"
  mkdir -p "$HOME/.local/bin"
  ln -sf "$V/bin/gpuhop" "$HOME/.local/bin/gpuhop"
  ln -sf "$V/bin/vastai" "$HOME/.local/bin/vastai"
  case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Add \$HOME/.local/bin to your PATH." ;; esac
fi
echo "Installed. Next: gpuhop init"
