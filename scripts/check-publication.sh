#!/bin/bash
# Run before every push: refuses to continue if the tree contains a secret, personal data or a private path.
# Personal terms (your name, domains, IPs, host names…) live OUTSIDE the repository, one per line, in
#   ${GPUHOP_DENYLIST:-$HOME/.config/gpuhop-publication/denylist.txt}
# `--selftest` plants fake leaks in a temporary copy and checks that every one of them is caught.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ "${1:-}" = "--selftest" ]; then
  T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
  cp -r "$ROOT/." "$T/"; rm -rf "$T/.git"
  first=$(grep -vE '^(#|$)' "${GPUHOP_DENYLIST:-$HOME/.config/gpuhop-publication/denylist.txt}" | head -1)
  printf 'x = "%s"\nkey = "hf_%s"\npath = "/home/someone/x"\n# Co-Authored-By: someone\n%s %s %s\n' \
    "$first" "$(printf 'a%.0s' $(seq 1 34))" '-----BEGIN' 'OPENSSH PRIVATE' 'KEY-----' > "$T/leak.txt"
  out=$(bash "$T/scripts/check-publication.sh" 2>&1); rc=$?
  n=$(printf '%s\n' "$out" | grep -c '✘')
  if [ $rc -ne 0 ] && [ "$n" -ge 3 ]; then echo "✔ selftest: the planted leaks were caught ($n kinds)"; exit 0; fi
  echo "✘ selftest FAILED: the checker did not catch planted leaks"; printf '%s\n' "$out"; exit 1
fi
cd "$ROOT" || exit 2
DENY="${GPUHOP_DENYLIST:-$HOME/.config/gpuhop-publication/denylist.txt}"
bad=0
say() { printf '✘ %s\n' "$*"; bad=1; }
G=(-rI --exclude-dir=.git --exclude-dir=__pycache__ --exclude=check-publication.sh)
# 1. generic secret shapes
if grep "${G[@]}" -nE -e '-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|hf_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9]{32,}|xox[baprs]-[A-Za-z0-9-]{10,}' .; then say "something that looks like a secret (above)"; fi
# 2. personal terms from the private denylist
if [ -f "$DENY" ]; then
  while IFS= read -r t; do
    [ -z "$t" ] && continue; case "$t" in \#*) continue;; esac
    if grep "${G[@]}" -niF -e "$t" . >/dev/null; then say "private term found: '$t'"; grep "${G[@]}" -niF -e "$t" . | head -3; fi
  done < "$DENY"
else say "no denylist at $DENY — create it (your name, domains, IPs, host names, one per line)"; fi
# 2b. your real Vast.ai key must not appear anywhere (compared without ever printing it)
for K in "$HOME/.config/vastai/vast_api_key" "$HOME/.vast_api_key"; do
  if [ -s "$K" ] && grep "${G[@]}" -qF -e "$(tr -d '\n' < "$K")" .; then say "your Vast.ai API key is in the tree!"; fi
done
# 3. home directories, private addresses, attribution trailers
if grep "${G[@]}" -nE -e '/home/[a-z][a-z0-9_-]*/|10\.66\.|192\.168\.|Co-Authored-By|Generated with|Claude-Session' . | grep -v 'home/you'; then say "private path / address / attribution trailer (above)"; fi
# 4. history must not contain trailers either
if [ -d .git ] && git log --format=%B 2>/dev/null | grep -qiE 'co-authored-by|claude-session|generated with'; then say "a commit message contains an attribution trailer"; fi
if command -v gitleaks >/dev/null; then
  gitleaks detect --no-banner --no-git -s . >/dev/null 2>&1 || say "gitleaks found something in the files (run: gitleaks detect --no-git -s .)"
  if [ -d .git ] && git rev-parse HEAD >/dev/null 2>&1; then gitleaks detect --no-banner -s . >/dev/null 2>&1 || say "gitleaks found something in the history"; fi
else echo "(gitleaks not installed: skipped — recommended: https://github.com/gitleaks/gitleaks)"; fi
[ $bad -eq 0 ] && echo "✔ clean: nothing private found" || exit 1
