# Writing a profile

A profile is one TOML file in `~/.config/gpuhop/profiles/` (a file with the same name as a shipped profile replaces it).
`gpuhop profiles` lists what is found; a profile with a mistake is rejected with a message that says what to fix.

```toml
description = "One line shown in the menu"
# fallback = "other-profile"   # tried when no machine fits this one (e.g. a smaller quantisation)
# engine = "ollama"            # "llama.cpp" (default) or "ollama": one .gguf file only, needs ~2x the model size in disk

[model]
main  = "Model-Q4_K_M.gguf"         # file given to llama-server (the first shard if the model is split)
alias = "gpuhop"                    # model name the API answers to
files = [
  { url = "https://huggingface.co/OWNER/REPO/resolve/<40-hex-commit>/Model-Q4_K_M.gguf", sha256 = "<64 hex>", size_gb = 18.56 },
]

[requirements]
gpu_ram_gb   = 24      # minimum VRAM (required)
disk_gb      = 32      # rented disk: model + ~10 GB margin (required)
cpu_ram_gb   = 32      # RAM your container may use (checked on the machine, not just in the ad)
cores        = 4
inet_mbps    = 500     # minimum advertised download speed
cuda         = "12.8"  # minimum driver CUDA version
max_wait_min = 8       # machines whose estimated download is longer are ignored
# server_cpu = true    # models split between GPU and RAM: prefers recent server CPUs, needs PCIe Gen4 x16
# gpu_mem_bw = 600     # minimum GPU memory bandwidth (GB/s)
# gpus = ["RTX_4090", "RTX_6000Ada"]   # restrict to these cards

[server]
context   = 65536
fit       = true       # llama.cpp places as many layers/experts on the GPU as fit, the rest in RAM
tool_test = "warn"     # "require" destroys the machine if tool calls fail; "off" skips the test
ram_bandwidth_gbs = 0  # > 0: measured with sysbench before the download; below it, the machine is rejected
args = ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--temp", "0.7"]   # extra llama-server arguments
```

## Getting the URL, size and sha256 of a file

On the model page, open *Files*, click the file: the *Copy download link* uses `main`; replace `main` by the commit hash shown
under *History* (pinning is mandatory, a moving branch is refused). The sha256 and the exact size are on the file's
page (*Git LFS Details*), or:

```bash
curl -s "https://huggingface.co/api/models/OWNER/REPO/revision/<commit>?blobs=true" \
  | python3 -c 'import json,sys; [print(s["rfilename"], s["size"], s["lfs"]["sha256"]) for s in json.load(sys.stdin)["siblings"] if s["rfilename"].endswith(".gguf")]'
```

## Rules of thumb

* VRAM ≈ model file + KV cache (≈ 0.5 GB per 8k tokens for a typical 30B MoE at `q8_0`) + ~1.5 GB. With `fit = true`,
  being short on VRAM only makes it slower, not impossible, provided `cpu_ram_gb` covers the rest.
* Split models (`-00001-of-00003.gguf`): list **every** shard in `files`, set `main` to the first one.
* Models with their own tool-call format (MiniMax, gpt-oss, …) rely on the chat template inside the GGUF and llama.cpp's
  `--jinja`. Keep `tool_test = "warn"` until you have seen it pass once.
* Check the licence of the model before using it commercially. Shipped profiles say which licence they use.

## Ollama profiles

With `engine = "ollama"`, sampling settings go in a `[server.options]` table (numbers only), e.g. `temperature = 0.7`, `top_p = 0.8`, `top_k = 20`, `repeat_penalty = 1.05`; `[server] args` is ignored. See [CLAUDE-CODE.md](CLAUDE-CODE.md#engines-llamacpp-or-ollama).
