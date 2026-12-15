"""Pick the best machine for a profile: the best value for money among the offers that satisfy it.
The price cap is a limit, not a target: among all machines under the cap, the best speed per dollar wins,
penalised by how long the download will take (you pay while waiting)."""
import re


def _query(p, max_price):
    r = p["requirements"]
    q = [f"gpu_ram>={r['gpu_ram_gb']}", "num_gpus=1", "verified=true", "reliability>0.98", f"disk_space>={r['disk_gb']}",
         f"inet_down>={r['inet_mbps']}", "direct_port_count>=2", f"cuda_max_good>={r['cuda']}", "compute_cap>=800",
         "cpu_arch=amd64", f"dph_total<={max_price}", "rentable=true"]
    if r["gpus"]:
        q.insert(0, "gpu_name in [" + ",".join(r["gpus"]) + "]")
    if r["gpu_mem_bw"]:
        q.append(f"gpu_mem_bw>={r['gpu_mem_bw']}")
    if r["cpu_ram_gb"]:
        q.append(f"cpu_ram>={r['cpu_ram_gb']}")
    if r["server_cpu"]:   # models split between GPU and RAM: more cores and a fast PCIe link matter
        q += [f"cpu_cores_effective>={max(r['cores'], 16)}", f"pcie_bw>={max(r['pcie'], 20)}"]
    elif r["cores"] > 4:
        q.append(f"cpu_cores_effective>={r['cores']}")
    return " ".join(q)


def wait_minutes(p, offer):
    """3 min of boot + download at 70 % of the advertised speed (capped at 5 Gbit/s: the CDN does not follow beyond)."""
    inet = min(max(offer.get("inet_down", 0), 50), 5000)
    return 3 + p["size_gb"] * 8000 / (inet * 0.7) / 60


def load_minutes(p):
    return p["server"].get("load_min", 1 + p["size_gb"] / 20)


def _cpu_bonus(offer):
    n = (offer.get("cpu_name") or "").upper()
    if re.search(r"EPYC 9\d{3}|XEON.*(6[5-9]\d{2}|8[4-9]\d{2}|PLATINUM 8[45]|GOLD 6[45])|GRANITE|SAPPHIRE|EMERALD", n):
        return 1.5   # recent server CPUs: DDR5, 8-12 memory channels
    if "EPYC" in n or "XEON" in n or "THREADRIPPER" in n:
        return 1.0
    return 0.6       # desktop CPUs: 2 memory channels only


def _score(p, o):
    if p["requirements"]["server_cpu"]:   # speed is bounded by RAM bandwidth and PCIe, not by the GPU
        base = 600 * _cpu_bonus(o) * min(o.get("pcie_bw", 20), 32) / 25
    else:
        base = o.get("gpu_mem_bw", 0)
    return base / (o["dph_total"] * (90 + 3 * wait_minutes(p, o)))


def choose(vast, p, max_price, exclude=()):
    """Returns (choice dict or None, number of acceptable candidates)."""
    r = p["requirements"]
    offers = vast.search(_query(p, max_price), r["disk_gb"])
    offers = [o for o in offers if o["dph_total"] <= max_price and str(o["machine_id"]) not in set(map(str, exclude))]
    ok = [o for o in offers if wait_minutes(p, o) <= r["max_wait_min"]]
    if not ok:
        return None, len(offers)
    o = max(ok, key=lambda x: _score(p, x))
    wait = wait_minutes(p, o)
    return dict(offer=o["id"], machine=o["machine_id"], gpu=o["gpu_name"], price=round(o["dph_total"], 3),
                where=o.get("geolocation") or "?", mbit=int(o.get("inet_down", 0)), wait_min=round(wait),
                total_min=round(wait + load_minutes(p)), ram_gb=round(o.get("cpu_ram", 0) / 1000),
                cpu=o.get("cpu_name") or "?"), len(ok)
