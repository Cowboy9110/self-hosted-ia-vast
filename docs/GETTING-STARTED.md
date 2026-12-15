# Getting started

**Goal:** a private AI model on a rented GPU, reachable at `http://127.0.0.1:8321` on your computer, that shuts itself down
when you stop using it. Cost: about $0.20–0.80 per hour of use, nothing when off.

## First, choose where `ia` runs

| | **A. On your PC** | **B. On a VPS / server** |
|---|---|---|
| Good for | trying it, occasional use | always-on server, several devices, automatic safety net after reboots |
| `ia` is installed on | your PC | the VPS |
| The model is reachable at | `127.0.0.1:8321` on your PC | `127.0.0.1:8321` on the VPS, then forwarded to your PC |
| Auto-shutdown works if the PC sleeps? | **no** (run `ia down` before closing the lid) | **yes** (the VPS stays on) |

Not sure? Start with **A**. Both need the same account, covered next.

## 0. Your Vast.ai account (once, in a browser)
1. Create an account at https://cloud.vast.ai/ and add credit (*Billing*; $5 is plenty to start).
2. Open https://cloud.vast.ai/account/ → *API Keys* → create a key → keep it at hand.

---

## A. Steps on your PC (Linux, macOS, or Windows with WSL)

You need Python 3.9+ and `ssh` (`python3 --version`, `ssh -V`).

1. **Install**: `pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast`
   (no pipx? `curl -fsSL https://raw.githubusercontent.com/Cowboy9110/self-hosted-ia-vast/main/install.sh | sh`). Check: `ia --version`.
2. **Configure**: `ia init`: paste the API key (nothing is displayed) and the maximum price per hour (e.g. `0.8`).
3. **Start**: `ia up`, pick a profile by its number (`code` is a good first choice), confirm. Wait about 6 minutes. Keep the
   terminal open meanwhile (Ctrl-C, or closing it, destroys the machine and stops billing). When you see `Ready … http://127.0.0.1:8321/v1`, it works.
4. **Use it** from your tools: see *Connecting your tools* below.
5. **Stop**: `ia down` (automatic after 15 min without use).
6. **Recommended, once**: `ia install-timer`: the automatic stop then also works after a reboot of your PC.

## B. Steps on the VPS, then on your PC

### On the VPS (over SSH)
You need Python 3.9+ and `ssh`. Debian/Ubuntu: `sudo apt install pipx python3-venv openssh-client`.
1. **Install**: `pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast` then `pipx ensurepath` (reopen the session).
2. **Configure**: `ia init` (API key + maximum price per hour).
3. **Safety net, once**: `ia install-timer && loginctl enable-linger "$USER"`. A stray machine gets stopped even after a reboot or logout.
4. **Start**: `ia up`, pick a profile, confirm, wait ~6 minutes. The model is now at `127.0.0.1:8321` **on the VPS**.

### On your PC
5. **Forward the port** so the VPS's `127.0.0.1:8321` appears on your PC:
   `ssh -N -L 8321:127.0.0.1:8321 you@your-vps` (leave it running, or add `-f` to run it in the background).
6. **Use it** from your tools at `http://127.0.0.1:8321/v1`: see below.
7. **Stop**: on the VPS, `ia down` (also automatic after 15 min idle). **Never expose port 8321 to the Internet**: the model server has no authentication.

---

## Connecting your tools (on the machine where you work)

| Tool | Setting |
|---|---|
| **OpenAI-compatible tools** (Aider, Continue, OpenCode, scripts…) | base URL `http://127.0.0.1:8321/v1`, API key anything (`none`), model `ia` |
| **Tools speaking the Anthropic API** | `ANTHROPIC_BASE_URL=http://127.0.0.1:8321`, `ANTHROPIC_AUTH_TOKEN=none` |
| **A chat web page** | see next section |

Quick test: `curl http://127.0.0.1:8321/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"ia","messages":[{"role":"user","content":"Say hello."}]}'`

## A chat web page (Open WebUI) in front of it

`ia` provides the model server, not a web page. [Open WebUI](https://github.com/open-webui/open-webui) is a ready-made chat page you run
next to it. *(Commands below follow Open WebUI's documentation; they have not been tested by this project.)*

```bash
docker run -d --name open-webui --network=host -e PORT=3000 -e HOST=127.0.0.1 \
  -e OPENAI_API_BASE_URL=http://127.0.0.1:8321/v1 -e OPENAI_API_KEY=none \
  -e ANONYMIZED_TELEMETRY=false -e SCARF_NO_ANALYTICS=true -e DO_NOT_TRACK=true \
  -v open-webui:/app/backend/data ghcr.io/open-webui/open-webui:main
```
Then open `http://localhost:3000`, create the local admin account, pick the model `ia`.
- **Setup A:** run it on your PC.
- **Setup B:** run it on the VPS and forward port 3000 as in step 5 (`-L 3000:127.0.0.1:3000`), or run it on your PC.

Starting and stopping the GPU is still done with `ia up` / `ia down`.

## When something goes wrong

| What you see | What to do |
|---|---|
| `ia` starts another program | the Internet Archive tool has the same name: run `pipx uninstall internetarchive`, or install `ia` on another account |
| `ia: command not found` | `pipx ensurepath`, open a new terminal |
| `Vast.ai rejected the key` | re-copy the key from https://cloud.vast.ai/account/ , run `ia init` again |
| *No machine under your price cap* | retry in a few minutes, or `ia up --max-price 1.0` (never above the cap in the settings) |
| *Machine does not match the ad* | normal: it was destroyed and another is tried (2 max). Nothing is left running |
| *destruction … is NOT confirmed* | Vast did not confirm: open https://cloud.vast.ai/instances/ and destroy it there. `ia` keeps trying every 2 minutes |
| Doubt about billing | `ia status`, or https://cloud.vast.ai/instances/ |
| Anything else | `ia doctor`, then open an issue with the output of `ia report` (no secret in it) |

Next: [Customize the model, the machine, the price](CUSTOMIZE.md) · [Profile reference](PROFILES.md) · [Security model](SECURITY-MODEL.md)
