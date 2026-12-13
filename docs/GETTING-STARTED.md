# Getting started: from zero to a working AI in 10 minutes

This guide takes you from nothing to a model answering your questions, in order. Follow the numbers.

**What you will have at the end:** a private AI model (an open-source LLM) running on a rented GPU, reachable from your
computer at `http://127.0.0.1:8321`, that **shuts itself down** when you stop using it. Cost: roughly **$0.20–0.80 per hour of use**,
nothing when it is off.

**What this tool is, and is not.** gpuhop rents the GPU, installs the model and opens the connection. It does **not** include
a chat web page: you plug the address above into the tool you like (a chat app, a coding assistant, a script). Step 5 shows how.

---

## 0. What you need (5 minutes, once)

| You need | Where to get it |
|---|---|
| A computer or server with **Linux or macOS** (Windows: use WSL) | – |
| **Python 3.9+** and the **`ssh`** command | already there on most systems (`python3 --version`, `ssh -V`) |
| A **Vast.ai account with credit** (≥ $5 is plenty to start) | https://cloud.vast.ai/ → sign up → *Billing* → add credit |
| A **Vast.ai API key** | https://cloud.vast.ai/account/ → *API Keys* → create one → copy it |

## 1. Install

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast
```
No `pipx`? Use the installer instead (it creates its own virtualenv):
```bash
curl -fsSL https://raw.githubusercontent.com/Cowboy9110/self-hosted-ia-vast/main/install.sh | sh
```
Check: `gpuhop --version` prints a version number.

## 2. Configure (once)

```bash
gpuhop init
```
It asks two things: your **API key** (paste it, nothing is displayed) and the **maximum price per hour** you accept
(e.g. `0.8`). It then creates a dedicated SSH key and checks the connection to Vast.ai.
`gpuhop doctor` re-checks everything and says what to fix. Want a different model or machine, price or idle time? See [CUSTOMIZE.md](CUSTOMIZE.md).

## 3. Start the AI

```bash
gpuhop up
```
Pick a profile (type its number): **`code`** is a good first choice (a 30B coding model, ~6 minutes). gpuhop then:
finds the best machine under your price cap → shows its price and wait → **asks you to confirm** → rents it, checks it is
really what was advertised, downloads the model, starts it, opens the connection. The last line tells you it is ready:

```
✔ Ready in 6 min. OpenAI-compatible API: http://127.0.0.1:8321/v1
```
Billing starts when the machine is created, not when it is ready. **Don't close the terminal while it prepares**; Ctrl-C
destroys the machine and stops billing.

## 4. Check that it works

```bash
curl http://127.0.0.1:8321/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"gpuhop","messages":[{"role":"user","content":"Say hello in one sentence."}]}'
```
You get a JSON answer with the model's reply.

## 5. Use it from your tools

The address is the same for everything. Pick what you use:

| Tool | Setting |
|---|---|
| **Any OpenAI-compatible tool** (Aider, Continue, OpenCode, scripts…) | base URL `http://127.0.0.1:8321/v1`, API key: anything (e.g. `none`), model `gpuhop` |
| **A tool that speaks the Anthropic API** (some coding assistants) | `ANTHROPIC_BASE_URL=http://127.0.0.1:8321`, `ANTHROPIC_AUTH_TOKEN=none` |
| **A chat web page** such as [Open WebUI](https://github.com/open-webui/open-webui) or [LobeChat](https://github.com/lobehub/lobe-chat), run with Docker on your computer | add an "OpenAI" connection with the base URL above (from a container, use `http://host.docker.internal:8321/v1`) |

## 6. Stop (important)

```bash
gpuhop down
```
It also happens automatically after **15 minutes without a request** (and never while the model is still writing an answer).
`gpuhop status` shows what is running and what it cost. After a long session, glance at https://cloud.vast.ai/instances/ once.

---

## On a server / VPS

Do steps 0–3 over SSH, then run once:
```bash
gpuhop install-timer && loginctl enable-linger "$USER"
```
This adds a safety net that survives logouts and reboots. To reach the model from your laptop, forward the port:
`ssh -L 8321:127.0.0.1:8321 you@your-server`. **Never expose port 8321 to the Internet** (no authentication on the model server).

## When something goes wrong

| What you see | What to do |
|---|---|
| `gpuhop: command not found` | `pipx ensurepath` (or add `~/.local/bin` to your PATH), open a new terminal |
| `Vast.ai rejected the key` | re-copy the key from https://cloud.vast.ai/account/ , run `gpuhop init` again |
| *No machine under your price cap* | the market changes by the minute: retry in a few minutes, or raise the cap with `gpuhop up --max-price 1.0` (never above the cap in `config.toml`) |
| *Machine does not match what was advertised* | normal: gpuhop destroyed it and tries another (max 2 per attempt). Nothing is left running |
| Not sure if something still bills | `gpuhop status`, or https://cloud.vast.ai/instances/ |
| Anything else | `gpuhop doctor`, then open an issue with the output of `gpuhop report` (it contains no secret) |

More: [How it works](HOW-IT-WORKS.md) · [Customize](CUSTOMIZE.md) · [Profile reference](PROFILES.md) · [Security model](SECURITY-MODEL.md)
