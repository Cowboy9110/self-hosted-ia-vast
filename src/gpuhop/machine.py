"""Check, ON the rented machine and before downloading anything, that it really delivers what the offer advertised
(the container's RAM limit, free VRAM, cores, disk, PCIe link, RAM bandwidth). A failing machine is destroyed and
the next one is tried: you never pay to download a model onto a machine that cannot run it."""
import json
import time

from . import config
from .util import _, num, paint, parse_probe

PROBE = r'''
cg=none
[ -r /sys/fs/cgroup/memory.max ] && cg=$(cat /sys/fs/cgroup/memory.max) || { [ -r /sys/fs/cgroup/memory/memory.limit_in_bytes ] && cg=$(cat /sys/fs/cgroup/memory/memory.limit_in_bytes); }
echo "cgroup_ram=$cg"
echo "memtotal=$(awk '/MemTotal/{print $2*1024}' /proc/meminfo)"
echo "memavail=$(awk '/MemAvailable/{print $2*1024}' /proc/meminfo)"
nvidia-smi --query-gpu=name,memory.total,memory.used,pcie.link.gen.max,pcie.link.width.max --format=csv,noheader,nounits 2>/dev/null | head -1 \
  | awk -F', ' '{gsub(/ /,"_",$1); print "gpu="$1; print "vram_total_mib="$2; print "vram_used_mib="$3; print "pcie_gen_max="$4; print "pcie_width_max="$5}'
echo "nproc=$(nproc)"
echo "disk_free=$(df -B1 --output=avail /workspace 2>/dev/null | tail -1 | tr -d ' ')"
if [ "$BW" = 1 ] && command -v sysbench >/dev/null; then
  T=$(nproc); [ "$T" -gt 16 ] && T=16
  R=$(sysbench memory --threads=$T --memory-scope=local --memory-block-size=256M --memory-total-size=48G --memory-oper=read run 2>/dev/null | grep -oE '\(([0-9.]+) MiB/sec\)' | grep -oE '[0-9.]+')
  echo "membw_mib_s=${R:-0}"
fi
'''

G = 1e9


def evaluate(p, probe_text):
    """Returns (all_ok, criteria list). `probe_text` is the raw, untrusted output of PROBE."""
    d = parse_probe(probe_text)
    r = p["requirements"]
    ram_min = float(r["cpu_ram_gb"])
    mt, cg = num(d, "memtotal"), num(d, "cgroup_ram")
    eff = min(cg, mt) if cg > 0 else mt   # what the container may really use, not what the host has
    crit = []

    def add(name, value, need, good, text):
        crit.append(dict(criterion=name, value=value, need=need, ok=bool(good), text=text))

    if ram_min:
        add("RAM", round(eff / G), ram_min, eff >= ram_min * G * 0.97, f"{eff / G:.0f} GB (need {ram_min:.0f})")
        add("RAM free", round(num(d, "memavail") / G), 0, num(d, "memavail") >= 0.5 * min(eff, ram_min * G),
            f"{num(d, 'memavail') / G:.0f} GB")
    vram_need = r["gpu_ram_gb"] * 1024 * 0.93   # a "48 GB" card reports ~46 000 MiB
    add("VRAM", round(num(d, "vram_total_mib")), round(vram_need), num(d, "vram_total_mib") >= vram_need,
        f"{num(d, 'vram_total_mib'):.0f} MiB ({d.get('gpu', '?')})")
    add("VRAM in use", round(num(d, "vram_used_mib")), 2000, num(d, "vram_used_mib") <= 2000, f"{num(d, 'vram_used_mib'):.0f} MiB")
    add("CPU cores", round(num(d, "nproc")), r["cores"], num(d, "nproc") >= r["cores"], f"{num(d, 'nproc'):.0f}")
    need_disk = p["size_gb"] + 4
    add("Free disk", round(num(d, "disk_free") / G), round(need_disk), num(d, "disk_free") >= need_disk * G,
        f"{num(d, 'disk_free') / G:.0f} GB (need {need_disk:.0f})")
    if r["server_cpu"] or r["pcie"]:
        gen, wid = num(d, "pcie_gen_max"), num(d, "pcie_width_max")
        add("PCIe link", f"gen{gen:.0f} x{wid:.0f}", "gen4 x16", gen >= 4 and wid >= 16, f"gen {gen:.0f} x{wid:.0f}")
    bw_need = p["server"].get("ram_bandwidth_gbs", 0)
    if bw_need:
        bw = num(d, "membw_mib_s") * 1.048576 / 1000
        add("RAM bandwidth", round(bw, 1), bw_need, bw >= bw_need, f"{bw:.0f} GB/s measured (need {bw_need})")
    return all(c["ok"] for c in crit), crit


def show(crit):
    for c in crit:
        mark = paint(32, "✔") if c["ok"] else paint(31, "✘")
        print(f"  {mark} {c['criterion']}: {c['text']}")


def log_check(p, choice, ok, crit):
    try:
        with open(config.state_dir() / "machines.log", "a") as f:
            f.write(json.dumps(dict(t=time.strftime("%F %T"), type="check", profile=p["name"], machine=choice["machine"],
                                    gpu=choice["gpu"], price_usd_h=choice["price"], accepted=ok,
                                    criteria=[{k: c[k] for k in ("criterion", "value", "need", "ok")} for c in crit])) + "\n")
    except OSError:
        pass
