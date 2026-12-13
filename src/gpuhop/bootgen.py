"""Builds the script the rented machine runs at start-up (installs tools and llama.cpp, then downloads the model),
and the command that starts the model server. Everything user-controlled is quoted with shlex."""
import shlex

from .remote import ENGINE_PORT, FACADE_PORT

PACKAGES = "aria2 openssh-server curl ca-certificates libgomp1 nginx-light sysbench"


def download_list(p):
    out = []
    for f in p["model"]["files"]:
        name = f["url"].rsplit("/", 1)[-1]
        out.append(f"{f['url']}\n dir=/workspace/models\n out={name}\n checksum=sha-256={f['sha256']}")
    return "\n".join(out)


def boot_script(p, cfg):
    tag = cfg["llama_cpp_tag"]
    base = f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}"
    gate = "while [ ! -f /workspace/dl/GO ]; do sleep 1; done\n  " if p["gate_download"] else ""
    return f"""#!/bin/bash
exec >>/var/log/gpuhop-boot.log 2>&1; echo "=== boot $(date) profile={shlex.quote(p['name'])}"
touch /root/.no_auto_tmux
if ! {{ command -v aria2c && command -v sshd && command -v nginx && command -v curl; }} >/dev/null 2>&1; then
  apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends {PACKAGES} \\
    || DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends aria2 openssh-server curl ca-certificates libgomp1 nginx
fi
pgrep -x sshd >/dev/null || {{ mkdir -p /run/sshd; ssh-keygen -A; /usr/sbin/sshd -p 22 -o PasswordAuthentication=no -o PermitRootLogin=prohibit-password -o KbdInteractiveAuthentication=no; }}
mkdir -p /workspace/dl /workspace/models /workspace/llama /var/log/gpuhop
cat > /workspace/dl/list.txt <<'LISTEOF'
{download_list(p)}
LISTEOF
( {gate}aria2c -j4 -x16 -s16 -k32M --file-allocation=none --console-log-level=warn --summary-interval=10 \\
    --check-integrity=true -i /workspace/dl/list.txt && touch /workspace/dl/OK || touch /workspace/dl/FAIL ) >/var/log/gpuhop/download.log 2>&1 </dev/null &
( for U in {base}/llama-{tag}-bin-ubuntu-cuda-12.8-x64.tar.gz {base}/cudart-llama-{tag}-bin-ubuntu-cuda-12.8-x64.tar.gz; do
    aria2c -q -x8 -s8 -d /tmp -o llama.tgz "$U" && tar xzf /tmp/llama.tgz --strip-components=1 -C /workspace/llama; rm -f /tmp/llama.tgz
  done; [ -x /workspace/llama/llama-server ] && touch /workspace/dl/LLAMA_OK || touch /workspace/dl/LLAMA_FAIL ) </dev/null &
"""


def server_command(p, nthreads):
    s = p["server"]
    cmd = ["./llama-server", "-m", f"/workspace/models/{p['model']['main']}", "--alias", p["model"]["alias"],
           "--host", "127.0.0.1", "--port", str(ENGINE_PORT), "--jinja", "-c", str(s["context"]), "-np", "1",
           "-t", str(nthreads), "-tb", str(nthreads), "--no-webui", "--reasoning-format", "auto"]
    if s["fit"]:   # llama.cpp measures the free VRAM and puts as many experts on the GPU as it can
        cmd += ["--fit", "on", "--fit-target", "1536"]
    cmd += [str(a) for a in s["args"]]
    return ("cd /workspace/llama && LD_LIBRARY_PATH=/workspace/llama:${LD_LIBRARY_PATH:-} nohup setsid "
            + " ".join(shlex.quote(c) for c in cmd) + " >/var/log/gpuhop/server.log 2>&1 </dev/null &")


# Facade: a tiny nginx in front of the model server. Its access log (method and path only, never the body, never the
# query string) is how gpuhop knows the last time somebody really used the model.
NGINX_CONF = f"""worker_processes 1; pid /run/gpuhop-nginx.pid; error_log /var/log/gpuhop/nginx-error.log;
events {{ worker_connections 256; }}
http {{
  log_format m '$time_iso8601 $request_method $uri';
  access_log off;
  server {{
    listen 127.0.0.1:{FACADE_PORT};
    location / {{
      access_log /var/log/gpuhop-access.log m;
      proxy_pass http://127.0.0.1:{ENGINE_PORT}; proxy_http_version 1.1; proxy_set_header Connection "";
      proxy_buffering off; proxy_request_buffering off; proxy_read_timeout 7200s; proxy_send_timeout 7200s; client_max_body_size 0;
    }}
  }}
}}
"""

START_FACADE = "rm -f /etc/nginx/sites-enabled/default; nginx -s stop 2>/dev/null; sleep 1; nginx -c /workspace/gpuhop-nginx.conf"

# One probe for the idle guard: "<gpu busy 0|1> <epoch of the last request>"
IDLE_PROBE = f"""ACT=0
[ -f /var/log/gpuhop-access.log ] && ACT=$(stat -c %Y /var/log/gpuhop-access.log)
OCC=0
for i in 1 2 3 4 5 6; do U=$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | head -1); [ "${{U:-0}}" -gt 5 ] 2>/dev/null && OCC=1; sleep 0.5; done
command -v curl >/dev/null && curl -s -m 3 127.0.0.1:{ENGINE_PORT}/slots 2>/dev/null | grep -Eq '"is_processing": *true' && OCC=1
echo "$OCC $ACT"
"""
