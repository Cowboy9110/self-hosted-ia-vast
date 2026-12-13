# Claude Code on your PC, answered by your model

`gpuhop claude` starts [Claude Code](https://docs.claude.com/claude-code) (install it first) wired to the model gpuhop rented for you.
No Anthropic account, no API key.

```bash
gpuhop up uncensored-code      # 1. rent and start a model (see the README for the profiles)
gpuhop claude                  # 2. coding assistant in the current folder
gpuhop down                    # 3. stop billing when you are done
```

## What it does (and does not)

* Opens (or reuses) the SSH tunnel to `127.0.0.1:<local_port>` and points Claude Code at it.
* Uses **its own configuration folder** (`<gpuhop config>/claude`): your usual Claude Code login and settings are never read or changed.
* **Removes every `ANTHROPIC_*`, `CLAUDE_*`, `AWS_BEARER*`, `CLOUD_ML*` variable** from the environment, then sets its own: a real key can never reach the rented machine.
* Turns off telemetry, error reporting, auto-update and non-essential traffic. The context size follows the profile (`[server] context`).
* Denies Claude Code's built-in `WebSearch` (it only exists with Anthropic's service) and replaces it with `web_search` (below).
* Permission prompts stay **on**. `--auto-approve` removes them: the model can then run commands on your PC without asking, so use it only in a throw-away folder or a VM.

Model on your **VPS** (`gpuhop up` ran there) and Claude Code on your PC? Forward the port, then pass the address:

```bash
ssh -N -L 8321:127.0.0.1:8321 you@your-vps      # keep it open
gpuhop claude --url http://127.0.0.1:8321 --model gpuhop
```
`--url` only accepts `http://127.0.0.1:PORT` or `http://localhost:PORT`: prompts are never sent in clear text to another address.

## Web search

Search goes through **your own** [SearXNG](https://docs.searxng.org/) so no search account or key is needed and nothing is sent to a third party you did not choose.

1. Run SearXNG on your PC (for example with Docker: `docker run -d --name searxng -p 127.0.0.1:8890:8080 searxng/searxng`) and enable the JSON format in its `settings.yml`: `search: { formats: [html, json] }`.
2. `gpuhop config search_url http://127.0.0.1:8890`
3. `gpuhop claude`: the model now has a `web_search` tool (query, language, count). Results are labelled *untrusted* for the model.

Without `search_url`, there is simply no search tool. The server (`gpuhop mcp-search`) is a ~100 line, dependency-free MCP program: read `src/gpuhop/mcp_search.py`.

## Engines: llama.cpp or Ollama

A profile says `engine = "llama.cpp"` (default) or `engine = "ollama"`. Override once with `gpuhop up NAME --engine ollama`.

| | llama.cpp | Ollama |
|---|---|---|
| Split models (several files) | yes | **no** (one `.gguf` only) |
| Disk needed | model size | about **2 × model size** (it imports a copy, the original is then deleted) |
| Sampling settings | `[server] args` (flags) | `[server.options]` (numbers: `temperature`, `top_p`, `top_k`, `repeat_penalty`…) |
| Notes | `--fit` places the experts on the GPU automatically | flash attention, q8 KV cache, model kept loaded |

> The Ollama engine and `gpuhop claude` are covered by offline tests only; they have not been run on a real GPU in this repository yet.
