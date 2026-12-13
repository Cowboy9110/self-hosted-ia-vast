import json
import os
import tempfile
from pathlib import Path

FIX = Path(__file__).parent / "fixtures"


def temp_home():
    d = tempfile.mkdtemp(prefix="gpuhop-test-")
    os.environ["GPUHOP_HOME"] = d
    from gpuhop import config
    config.ensure_dirs()
    return d


def offers():
    return json.load(open(FIX / "offers.json"))


class FakeVast:
    """Stands in for gpuhop.vast.Vast: no network, records what would have cost money."""

    def __init__(self, offers_list=None, create_ok=True):
        self.offers = offers_list if offers_list is not None else offers()
        self.created, self.destroyed, self.live = [], [], []
        self.create_ok = create_ok
        self.status = "running"
        self.queries = []

    def search(self, query, storage_gb):
        self.queries.append(query)
        return list(self.offers)

    def instances(self):
        return [dict(i) for i in self.live]

    def instance(self, iid):
        return dict(id=iid, actual_status=self.status, public_ipaddr="203.0.113.7", ports={"22/tcp": [{"HostPort": "40022"}]})

    def create(self, offer_id, image, disk_gb, label, env, onstart):
        if not self.create_ok:
            return None
        iid = 5000 + len(self.created)
        self.created.append(dict(offer=offer_id, image=image, disk=disk_gb, label=label, env=env, onstart=onstart))
        self.live.append(dict(id=iid, actual_status="running", start_date=0, dph_total=0.3, gpu_name="X", label=label))
        return iid

    def destroy(self, iid):
        self.destroyed.append(iid)
        self.live = [i for i in self.live if i["id"] != iid]
        return True


GOOD_PROBE = """cgroup_ram=max
memtotal=270000000000
memavail=250000000000
gpu=NVIDIA_RTX_3090
vram_total_mib=24576
vram_used_mib=3
pcie_gen_max=4
pcie_width_max=16
nproc=32
disk_free=900000000000
membw_mib_s=150000
"""


class FakeRemote:
    """Scripted machine. `probe` is what the verification script prints; downloads finish after `dl_polls` polls."""
    probe = GOOD_PROBE
    dl_polls = 3
    idle_probe = "0 0"
    instances = []

    def __init__(self, ip, port):
        self.ip, self.port = ip, port
        self.polls = 0
        FakeRemote.instances.append(self)
        self.commands = []

    def alive(self):
        return True

    def run(self, command, *, stdin=None, timeout=60):
        self.commands.append(command)
        if "test -f /workspace/dl/OK" in command:
            self.polls += 1
            return (0 if self.polls > self.dl_polls else 1), "", ""
        if "test -f /workspace/dl/LLAMA_OK" in command:
            return 0, "", ""
        if "test -f" in command:
            return 1, "", ""
        if command.startswith("du -sc"):
            return 0, str(self.polls * 6_000_000_000), ""
        if command == "nproc":
            return 0, "32\n", ""
        if "/health" in command:
            return 0, '{"status":"ok"}', ""
        if "/api/version" in command:
            return 0, '{"version":"0.40.21"}', ""
        if "/api/ps" in command:
            return 0, '{"models":[{"name":"gpuhop"}]}', ""
        if "pgrep -x llama-server" in command:
            return 0, "", ""
        return 0, "", ""

    def script(self, text, env=None, timeout=90):
        self.commands.append("script:" + text[:40])
        if "ACT=0" in text:
            return 0, FakeRemote.idle_probe + "\n", ""
        return 0, FakeRemote.probe, ""
