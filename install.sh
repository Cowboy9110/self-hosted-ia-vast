#!/bin/sh
# ia installer: needs python3 (>= 3.9) and ssh. Installs with pipx when available, otherwise in its own virtualenv.
set -eu
REPO="${IA_REPO:-git+https://github.com/Cowboy9110/self-hosted-ia-vast}"
command -v ssh >/dev/null 2>&1 || { echo "The OpenSSH client (ssh) is missing: install it first." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 is missing." >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "Python 3.9 or newer is required." >&2; exit 1; }
OLD=$(command -v ia 2>/dev/null || true)
if [ -n "$OLD" ] && ! "$OLD" --help 2>/dev/null | grep -q install-timer; then
  echo "Another program named \`ia\` is already installed ($OLD), for example the Internet Archive tool. Remove or rename it first." >&2; exit 1
fi
if command -v pipx >/dev/null 2>&1; then
  pipx install --force "$REPO"
else
  V="${XDG_DATA_HOME:-$HOME/.local/share}/ia/venv"
  python3 -m venv "$V" || { echo "Cannot create a virtualenv (on Debian/Ubuntu: apt install python3-venv)." >&2; exit 1; }
  "$V/bin/pip" install --quiet --upgrade pip
  "$V/bin/pip" install --quiet "$REPO"
  mkdir -p "$HOME/.local/bin"
  ln -sf "$V/bin/ia" "$HOME/.local/bin/ia"
  ln -sf "$V/bin/vastai" "$HOME/.local/bin/vastai"
  case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Add \$HOME/.local/bin to your PATH." ;; esac
fi
echo "Installed. Next: ia init"
