# Make it yours

Everything personal lives in **two places**, and neither needs you to touch the code.

| What you want to change | Where | How |
|---|---|---|
| **The model** (which LLM runs) | a *profile* | `gpuhop profile new my-model --from code`, then edit the file |
| **The machine** (GPU memory, RAM, disk, GPU brand, download speed…) | the same *profile*, `[requirements]` | same file |
| **Your budget and habits** (price cap, idle time, port, language) | the *settings* | `gpuhop config` |
| **Model behaviour** (context length, extra llama.cpp options) | the profile, `[server]` | same file |

## Settings: `gpuhop config`

```
gpuhop config                       # lists every setting with a one-line explanation
gpuhop config idle_minutes 30       # change one
gpuhop config max_price_per_hour 1  # the hard cap, in your currency
gpuhop config currency EUR          # USD or EUR
```
| Setting | Default | Meaning |
|---|---|---|
| `max_price_per_hour` | 0.80 | **hard** cap, all-in (GPU + disk). A request above it is refused |
| `currency` | USD | `EUR` converts the cap with the ECB rate |
| `idle_minutes` | 15 | minutes without use before the machine is destroyed |
| `max_session_hours` | 12 | a machine is destroyed after this long, whatever happens |
| `local_port` | 8321 | where the model appears on your computer (`127.0.0.1` only) |
| `language` | auto | `en` or `fr` |
| `llama_cpp_tag` | b13171 | llama.cpp release installed on the rented machine |
| `ollama_tag` | v0.40.21 | Ollama release installed on the machine (profiles with `engine = "ollama"`) |
| `default_profile` | *(empty)* | profile started by a bare `gpuhop up` (empty = ask) |
| `search_url` | *(empty)* | your SearXNG address: enables web search in `gpuhop claude` |

## Your own profile: the model and the machine

```bash
gpuhop profile new my-model --from code    # copies the 'code' profile to <config dir>/profiles/my-model.toml
$EDITOR ~/.config/gpuhop/profiles/my-model.toml
gpuhop estimate my-model                   # price and wait right now, rents nothing
gpuhop up my-model
```
The file has three parts (full reference and how to find a model's URL and checksum: [PROFILES.md](PROFILES.md)):

**`[model]` — which model.** The download links of the `.gguf` files (any model on Hugging Face in GGUF format), each pinned to a
commit and with its sha256, and `main` = the first file.

**`[requirements]` — what machine you want.** Examples:

```toml
[requirements]
gpu_ram_gb   = 24      # smaller model → cheaper cards qualify
cpu_ram_gb   = 32
disk_gb      = 32      # model size + ~10 GB
cores        = 4
inet_mbps    = 500     # fast download = short wait
cuda         = "12.8"
max_wait_min = 8       # ignore machines whose estimated wait is longer
gpus = ["RTX_4090", "RTX_3090"]    # only these cards (optional)
# gpu_mem_bw = 900     # minimum GPU memory bandwidth in GB/s (optional): faster tokens
```
Rule of thumb: `gpu_ram_gb` ≈ model file + about 2 GB per 16k tokens of context + 2 GB. Asking for more than you need
shrinks the choice of machines and raises the price; asking for less than you need makes the model fail to load.
gpuhop measures the real machine before downloading and replaces it if it does not match.

**`[server]` — how the model runs.** `context` (tokens), `tool_test`, extra `args` for llama-server (e.g. `--temp 0.7`).

## Several profiles

Make as many as you like (`code-fast`, `chat-big`, `translate`…). `gpuhop profiles` lists them; `gpuhop up` shows a menu.
A profile of yours with the same name as a shipped one replaces it. Your files are in your configuration folder, so
updating gpuhop never overwrites them.
