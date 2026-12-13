# Self-Hosted IA through Vast.ai

*Command-line tool: `gpuhop`. Created by [Imad Bouzalmata](https://github.com/Cowboy9110).*

**Rent a cloud GPU only while you use it.** One command to start, one to stop, a hard price cap, and automatic
shutdown when you stop using it. Built on [Vast.ai](https://vast.ai) and [llama.cpp](https://github.com/ggml-org/llama.cpp).

> Français : [README.fr.md](README.fr.md)

```text
$ gpuhop up code
… Profile 'code' (try 1): best value under $0.8/h, wait ≤ 8 min
  → RTX 3090 at $0.199/h (US, AMD EPYC 7K62, RAM 32 GB, 5041 Mbit/s)
  ⏱  Estimated wait: ~6 min before ready (4 min of it to download 18.6 GB)
Rent this machine? [y/N] y
✔ Instance created: billing has started.
  …
✔ Ready in 6 min. OpenAI-compatible API: http://127.0.0.1:8321/v1   (Anthropic API: /v1/messages)
   Auto-stop after 15 min without use. Stop now: gpuhop down
```

You end up with a private model server on `http://127.0.0.1:8321`, speaking the OpenAI API (`/v1/chat/completions`) and
the Anthropic API (`/v1/messages`). Point any tool at it — a coding assistant, a chat UI, a script. When you stop
using it for 15 minutes, the machine is destroyed and nothing is billed any more.

## Why

A 48 GB GPU at home costs thousands; renting one by the hour costs cents. The catch is that a forgotten machine keeps
billing, a bad machine wastes your time, and setting one up by hand takes an afternoon. gpuhop removes the three problems:

| Problem | What gpuhop does |
|---|---|
| "I forgot to stop it" | Destroys the machine after **15 min idle** (configurable), after **12 h at most**, and if it stops answering. A long answer still being generated is never cut. |
| "It cost more than expected" | A **hard hourly cap** (disk included). It is a limit, not a target: you get the best value *under* it. One machine at a time. Failed start = instance destroyed. Instances of your account that gpuhop did not create are never touched. |
| "The machine was not what the ad said" | Before downloading a single byte, it measures **on the machine**: RAM really available to your container, free VRAM, cores, disk, PCIe link, RAM bandwidth. Not conforming → destroyed, next one tried. |
| "Setup is long and fiddly" | `gpuhop init` once, then `gpuhop up`. Python standard library + the official `vastai` CLI + `ssh`. No Docker, no config files to write. |
| "I do not trust a rented machine" | Dedicated SSH key, tunnel bound to `127.0.0.1`, no secret ever sent to the machine, its answers parsed strictly and never executed. No telemetry. See [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md). |

## Quick start (about 5 minutes the first time)

You need: a computer or VPS with Linux or macOS (Windows: use WSL), Python 3.9+, the `ssh` client, and a
[Vast.ai](https://cloud.vast.ai/) account with a few dollars of credit.

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast     # or: curl -fsSL https://raw.githubusercontent.com/Cowboy9110/self-hosted-ia-vast/main/install.sh | sh
gpuhop init        # asks for your Vast.ai API key and the maximum price per hour; creates a dedicated SSH key
gpuhop up          # menu of profiles with the price and the wait right now, then rents and prepares the machine
gpuhop down        # destroys everything (also happens automatically when idle)
```

Other commands: `gpuhop status` (what runs, what it cost so far), `gpuhop estimate` (price and wait for each profile,
rents nothing), `gpuhop doctor` (checks that everything is in place), `gpuhop report` (what was measured).

## Profiles

A profile is a small TOML file: which model, and what machine it needs.

| Profile | Model | GPU | Download | Good for |
|---|---|---|---|---|
| `code` | Qwen3-Coder 30B-A3B, Q4_K_M | 24 GB | 19 GB | coding assistants, ~6 min wait |
| `chat` | Qwen4 35B-A3B, UD-Q4_K_M | 40 GB | 35 GB | general chat and reasoning |
| `big` *(experimental)* | gpt-oss-120b, Q4_K_M, split GPU + RAM | 24 GB + 96 GB RAM | 63 GB | slower, much stronger |

Every model file is **pinned to a commit and verified by sha256** after download. Writing your own profile takes
five minutes: [docs/PROFILES.md](docs/PROFILES.md). Community fine-tunes are in [examples/](examples/).

## Using it

```bash
# OpenAI-compatible tools
export OPENAI_BASE_URL=http://127.0.0.1:8321/v1 OPENAI_API_KEY=none
# Anthropic-API tools (e.g. coding assistants that speak /v1/messages)
export ANTHROPIC_BASE_URL=http://127.0.0.1:8321 ANTHROPIC_AUTH_TOKEN=none
```

**On a VPS or server:** run `gpuhop install-timer` once (and `loginctl enable-linger $USER`). It adds a safety net that
keeps working after reboots and logouts. To use the model from your laptop, forward the port over SSH
(`ssh -L 8321:127.0.0.1:8321 you@your-vps`) or over your VPN. Do **not** expose port 8321 to the Internet: the model server has no authentication.

**On a laptop:** `gpuhop up` starts a small background watcher that does the auto-stop. If the laptop sleeps, the watcher
sleeps too and the machine keeps billing until the lid opens: run `gpuhop down` before closing it.

## Good to know

* **Privacy:** the model runs on a machine you rent from a third party. The machine's owner and Vast.ai can in principle
  see your prompts and the answers. Do not send what you cannot afford to expose to them. gpuhop keeps nothing on that
  machine except the model files and a log of *request paths* (never the content).
* **Money:** the cap is applied to the all-in hourly price (GPU + disk). Vast bills in dollars; with `currency = "EUR"`
  the cap is converted with the ECB rate. The guards are best effort: always check [cloud.vast.ai/instances](https://cloud.vast.ai/instances/) after a bad day. This project is not affiliated with Vast.ai.
* **Licences:** check each model's licence (profiles say which). Some community fine-tunes are non-commercial.
* **Status:** version 0.1. The start-up sequence, the guards and the machine checks are covered by offline tests
  (`python -m unittest discover -s tests -b`); real-world reports are welcome (`gpuhop report` prints what to attach).

## How it works

[docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md) · [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md) · [docs/PROFILES.md](docs/PROFILES.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

MIT licence — © 2026 Imad Bouzalmata.
