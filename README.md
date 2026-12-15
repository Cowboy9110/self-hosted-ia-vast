# Self-Hosted IA through Vast.ai

*Command-line tool: `gpuhop`. Created by [Imad Bouzalmata](https://github.com/Cowboy9110).* · [Français](README.fr.md)

**Run your own AI model on a rented GPU, only while you use it.** One command to start, one to stop, a hard price cap, and
automatic shutdown when idle. Open-source models (via [llama.cpp](https://github.com/ggml-org/llama.cpp) or [Ollama](https://ollama.com)) on [Vast.ai](https://vast.ai).
You end up with a private model server at `http://127.0.0.1:8321` that speaks the OpenAI and Anthropic APIs: plug in a chat app,
a coding assistant or a script.

> **Priority: the command line.** `gpuhop claude` opens [Claude Code](https://docs.claude.com/claude-code) on your computer, answered by *your* model, with web search. A chat web page is optional (Open WebUI, see the guide).

## Start here: 4 steps

You need a Linux/macOS computer (or a server), Python 3.9+, `ssh`, and a [Vast.ai](https://cloud.vast.ai/) account with a few dollars of credit and an API key.

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast   # 1. install
gpuhop init     # 2. paste your Vast.ai API key, choose your maximum price per hour
gpuhop up       # 3. pick a profile → it rents, checks and prepares the machine (~6 min)
gpuhop down     # 4. stop (also automatic after 15 min without use)
```
Then, while it runs: **`gpuhop claude`** (coding assistant in your terminal, 100 % your model).

## Featured models: pick one, switch any time

| Profile | Model | Engine | GPU memory | Good for |
|---|---|---|---|---|
| `uncensored-code` | Qwen4 35B-A3B *abliterated*, Q6_K, 128k context | Ollama | 38 GB | fast coding agent, 100 % on the GPU (measured on an RTX 6000 Ada: ~185 tok/s on a short prompt, ~145 at 13-53k tokens of context, ~100 at 65k) |
| `uncensored-xl` / `-xl-q3` | MiniMax-M2.7 *abliterated*, Q4_K_M / Q3_K_M | llama.cpp | 46 GB + lots of RAM | the strongest, slower (non-commercial licence) |
| `code`, `chat`, `big` | Apache-2.0 models, no modification | llama.cpp | 24-40 GB | the neutral choice |

*Abliterated* = community fine-tune with refusals removed: read each model card, you are responsible for what you run.

```bash
gpuhop up uncensored-code                      # start a featured model directly
gpuhop up uncensored-code --engine llama.cpp   # same model, other engine, one time
gpuhop config default_profile uncensored-code  # what a bare `gpuhop up` starts
gpuhop profile new mine --from uncensored-code # your own variant (model, context, GPU memory…)
```

## Claude Code + web search on your PC

```bash
gpuhop config search_url http://127.0.0.1:8890   # optional: your own SearXNG (JSON format enabled)
gpuhop claude                                    # Claude Code → your rented model
gpuhop claude -c                                 # extra arguments go to Claude Code (-c, -r…)
gpuhop claude --url http://127.0.0.1:8321        # model started on your VPS and forwarded to this PC
```
It needs [Claude Code](https://docs.claude.com/claude-code) installed, but **no Anthropic account and no key**: it uses its own config folder, strips every `ANTHROPIC_*`/`CLAUDE_*` variable, turns telemetry off and replaces its web tool by a search through *your* SearXNG. Permission prompts stay on unless you add `--auto-approve`. Details: [docs/CLAUDE-CODE.md](docs/CLAUDE-CODE.md).
**On your PC or on a VPS? The two paths have separate steps in the guide. New here? Read it first: [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md)** (prerequisites, where to find the API key,
connecting your tools, what to do if something fails).

## Make it yours

Nothing is hard-coded: you choose the model, the machine, the budget.

```bash
gpuhop config                              # price cap, idle time, port, language… (lists and changes them)
gpuhop profile new my-model --from code    # your own model and machine requirements (GPU memory, RAM, disk, GPU brand…)
```
Full guide: **[docs/CUSTOMIZE.md](docs/CUSTOMIZE.md)**. Ready-made profiles: see the table above. Every model file is pinned to a commit and verified by sha256.

## What it protects you from

| Problem | What gpuhop does |
|---|---|
| "I forgot to stop it" | Destroys the machine after **15 min idle** (configurable), after **12 h at most**, and if it stops answering. A long answer still being generated is never cut. |
| "It cost more than expected" | A **hard hourly cap**, disk included. One machine at a time. Failed or interrupted start (terminal closed included) = machine destroyed, and checked. Machines of your account that gpuhop did not create are never touched. |
| "The machine was not what the ad said" | Before downloading anything, it measures **on the machine**: RAM really available, free VRAM, cores, disk, PCIe, RAM bandwidth. Not conforming → destroyed, next one tried. |
| "I do not trust a rented machine" | Dedicated SSH key, tunnel bound to `127.0.0.1`, no secret ever sent to the machine, its answers parsed strictly and never executed. No telemetry. See [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md). |

## Good to know

* **Privacy:** the model runs on a machine rented from a third party: its owner and Vast.ai can in principle see your prompts and the answers. Do not send what you cannot afford to expose.
* **Money:** the cap applies to the all-in hourly price. The guards are best effort: glance at [cloud.vast.ai/instances](https://cloud.vast.ai/instances/) after a long session. Not affiliated with Vast.ai.
* **Server use:** run `gpuhop install-timer` once so the safety net survives reboots. Never expose port 8321 to the Internet.
* **Laptop:** if it goes to sleep, the machine keeps billing until it wakes: run `gpuhop down` before closing the lid.
* **Licences:** check each model's licence (profiles say which).
* **Status:** version 0.1. Covered by offline tests (`python -m unittest discover -s tests -b`); **not yet validated on a real GPU run in this repository**. Real-world reports are welcome: `gpuhop report` prints what to attach.

[Step-by-step guide](docs/GETTING-STARTED.md) · [Customize](docs/CUSTOMIZE.md) · [Profiles](docs/PROFILES.md) · [Security](docs/SECURITY-MODEL.md)

MIT licence — © 2026 Imad Bouzalmata.
