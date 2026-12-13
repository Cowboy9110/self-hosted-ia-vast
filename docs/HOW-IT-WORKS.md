# How it works

```
 your machine (laptop or VPS)                          Vast.ai                    rented machine (untrusted)
 ───────────────────────────                           ───────                    ──────────────────────────
 gpuhop up code
   1. search offers  ───────────────────────────────►  marketplace
   2. pick the best value under your cap
   3. create instance (boot script in an env var) ───►  starts the container ────►  installs aria2/sshd/nginx
   4. wait for SSH ◄────────────────────────────────────────────────────────────  sshd up
   5. run the verification script over SSH ─────────────────────────────────────►  prints RAM/VRAM/cores/disk/PCIe/bandwidth
      (strict parser; not conforming → destroy, next machine)
   6. "green light" (big models only) ──────────────────────────────────────────►  aria2c downloads the model, sha256 checked
   7. start llama-server + nginx facade ────────────────────────────────────────►  127.0.0.1:21435 (+ access log on :21434)
   8. open the tunnel   127.0.0.1:8321 ═══ ssh -L ═══════════════════════════════►  127.0.0.1:21434
   9. tool-call test on /v1/messages (profile setting)
  10. start the idle watcher (detached)
```

## Pieces

| File | Role |
|---|---|
| `chooser.py` | builds the Vast query from the profile, ranks offers: speed per dollar, penalised by the download wait |
| `bootgen.py` | the start-up script of the rented machine, the model server command, the nginx facade, the idle probe |
| `machine.py` | the verification script and the pass/fail rules |
| `session.py` | `up` and `down` (the money-safety logic lives here) |
| `guard.py` | the idle/age/unreachable rules |
| `tunnel.py` / `remote.py` | SSH: one control socket for the tunnel; hardened options for every connection |
| `vast.py` | the only module that talks to Vast.ai (through the official CLI) |

## The idle guard

Every 2 minutes the guard connects to the machine and reads two things: *when the last request finished* (the mtime of the
facade's access log) and *whether the GPU is working right now* (utilisation sampled 6 times, plus llama-server's `/slots`).
The machine is destroyed only when **no request for `idle_minutes` and the GPU is idle**. Starting point of the countdown:
the later of the last request and the moment the model became ready. Other rules: instance not running for 20 min,
older than `max_session_hours`, machine silent for 5 consecutive checks (~10 min).

`gpuhop up` starts the watcher for you. For servers, `gpuhop install-timer` adds a systemd user timer (or prints a cron
line) so a forgotten machine is stopped even if the watcher died.

## Why the download is checked on the machine first

Big models are 60–140 GB. Downloading that onto a machine that turns out to have 16 GB of RAM allowed to your container
(the host may have 500 GB, the container less) costs a quarter of an hour and some money. The verification script takes
seconds, so for large profiles (`gate_download`) nothing is downloaded before it passes. Small profiles download while the
checks run, to save time.

## Files on your machine

`~/.config/gpuhop/`: `config.toml`, `api_key` (mode 600), `id_ed25519` (dedicated key), `profiles/` (yours).
`~/.local/state/gpuhop/`: session state, `machines.log` (every machine tried, with the measured values), `measures.log`, `guard.log`.
Set `GPUHOP_HOME` to keep everything in one folder (used by the tests).
