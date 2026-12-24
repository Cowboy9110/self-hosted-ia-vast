import json
import os
import signal
import stat
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
import helpers
from helpers import FakeRemote, FakeVast

HOME = helpers.temp_home()
from ia import bootgen, chooser, config, guard, machine, profiles, session, state, tunnel, util  # noqa: E402
from ia.util import IaError  # noqa: E402

CFG = dict(config.DEFAULTS, max_price_per_hour=0.80)


class Profiles(unittest.TestCase):
    def test_shipped_profiles_load(self):
        allp = profiles.load_all()
        self.assertTrue({"code", "chat", "big"} <= set(allp))
        for p in allp.values():
            self.assertGreater(p["size_gb"], 1)
            for f in p["model"]["files"]:
                self.assertTrue(f["url"].startswith("https://huggingface.co/"))
                self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")
                self.assertRegex(f["url"], r"/resolve/[0-9a-f]{40}/")   # pinned to a commit, never a moving branch

    def test_featured_profiles_chain_and_gating(self):
        allp = profiles.load_all()
        self.assertEqual(allp["uncensored-xl"]["fallback"], "uncensored-xl-q3")
        self.assertTrue(allp["uncensored-xl"]["gate_download"])      # 138 GB: never download before the machine is verified
        self.assertFalse(allp["code"]["gate_download"])

    def test_bad_profiles_are_rejected_with_a_clear_message(self):
        d = config.config_dir() / "profiles"
        d.mkdir(exist_ok=True)
        base = open(os.path.join(os.path.dirname(profiles.__file__), "profiles", "code.toml")).read()
        for bad, why in ((base.replace("https://", "http://"), "https"), (base.replace('sha256 = "', 'sha256 = "00'), "sha256")):
            (d / "broken.toml").write_text(bad)
            with self.assertRaises(IaError) as cm:
                profiles.load_all()
            self.assertIn(why, str(cm.exception))
        (d / "broken.toml").unlink()


class Chooser(unittest.TestCase):
    def setUp(self):
        self.p = profiles.get("code")

    def test_picks_within_cap_and_wait(self):
        c, n = chooser.choose(FakeVast(), self.p, 0.80)
        self.assertIsNotNone(c)
        self.assertLessEqual(c["price"], 0.80)
        self.assertLessEqual(c["wait_min"], self.p["requirements"]["max_wait_min"])

    def test_lower_cap_never_exceeded(self):
        o = helpers.offers()
        cheapest = min(x["dph_total"] for x in o)
        c, n = chooser.choose(FakeVast(), self.p, cheapest - 0.001)
        self.assertIsNone(c)

    def test_excluded_machine_is_skipped(self):
        v = FakeVast()
        c1, _n = chooser.choose(v, self.p, 0.80)
        c2, _n = chooser.choose(v, self.p, 0.80, exclude=[c1["machine"]])
        self.assertNotEqual(c1["machine"], c2["machine"])

    def test_query_contains_the_guarantees(self):
        v = FakeVast()
        chooser.choose(v, self.p, 0.5)
        q = v.queries[0]
        for must in ("verified=true", "reliability>0.98", "dph_total<=0.5", "gpu_ram>=24", "disk_space>=32", "cpu_ram>=32", "rentable=true"):
            self.assertIn(must, q)

    def test_slow_download_is_penalised_by_the_wait_limit(self):
        o = helpers.offers()
        for x in o:
            x["inet_down"] = 60   # 60 Mbit/s: 19 GB would take > 50 min
        c, n = chooser.choose(FakeVast(o), self.p, 0.80)
        self.assertIsNone(c)


class Machine(unittest.TestCase):
    def test_conforming(self):
        ok, crit = machine.evaluate(profiles.get("code"), helpers.GOOD_PROBE)
        self.assertTrue(ok, crit)

    def test_container_ram_limit_is_what_counts(self):
        probe = helpers.GOOD_PROBE.replace("cgroup_ram=max", "cgroup_ram=8000000000")   # host has 270 GB, container 8
        ok, crit = machine.evaluate(profiles.get("code"), probe)
        self.assertFalse(ok)
        self.assertFalse([c for c in crit if c["criterion"] == "RAM"][0]["ok"])

    def test_vram_already_used_fails(self):
        ok, _c = machine.evaluate(profiles.get("code"), helpers.GOOD_PROBE.replace("vram_used_mib=3", "vram_used_mib=20000"))
        self.assertFalse(ok)

    def test_not_enough_disk_fails(self):
        ok, _c = machine.evaluate(profiles.get("code"), helpers.GOOD_PROBE.replace("disk_free=900000000000", "disk_free=10000000000"))
        self.assertFalse(ok)

    def test_ram_bandwidth_and_pcie_checked_for_big_profiles(self):
        p = profiles.get("big")
        ok, _c = machine.evaluate(p, helpers.GOOD_PROBE)
        self.assertTrue(ok, _c)
        ok, _c = machine.evaluate(p, helpers.GOOD_PROBE.replace("membw_mib_s=150000", "membw_mib_s=9000"))
        self.assertFalse(ok)
        ok, _c = machine.evaluate(p, helpers.GOOD_PROBE.replace("pcie_gen_max=4", "pcie_gen_max=3"))
        self.assertFalse(ok)

    def test_hostile_output_is_ignored_not_executed(self):
        evil = helpers.GOOD_PROBE + "$(touch /tmp/ia-pwned)\nnproc=$(id)\n`id`\nvram_total_mib=999999;rm -rf /\n"
        ok, crit = machine.evaluate(profiles.get("code"), evil)
        self.assertTrue(ok)   # the garbage lines did not override anything
        self.assertFalse(os.path.exists("/tmp/ia-pwned"))
        self.assertEqual(util.parse_probe("nproc=$(id)\nx=1;y"), {})


class Boot(unittest.TestCase):
    def test_boot_script_is_valid_bash_and_checksummed(self):
        for name in ("code", "chat", "big"):
            p = profiles.get(name)
            s = bootgen.boot_script(p, CFG)
            r = subprocess.run(["bash", "-n"], input=s, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            for f in p["model"]["files"]:
                self.assertIn("checksum=sha-256=" + f["sha256"], s)
            self.assertEqual("GO" in s, p["gate_download"])
            self.assertNotIn("api_key", s.lower())   # nothing secret ever goes to the rented machine

    def test_server_command_quotes_user_arguments(self):
        p = profiles.get("code")
        p = dict(p, server=dict(p["server"], args=["--x", "a b; touch /tmp/ia-pwned2"]))
        cmd = bootgen.server_command(p, 8)
        self.assertIn("'a b; touch /tmp/ia-pwned2'", cmd)
        self.assertIn("--jinja", cmd)
        self.assertIn("--host 127.0.0.1", cmd)   # never listens on a public interface

    def test_access_log_never_records_bodies_or_queries(self):
        self.assertIn("$request_method $uri", bootgen.NGINX_CONF)
        for forbidden in ("$request_body", "$args", "$query_string", "$request "):
            self.assertNotIn(forbidden, bootgen.NGINX_CONF)
        self.assertIn("listen 127.0.0.1", bootgen.NGINX_CONF)


class Config(unittest.TestCase):
    def test_api_key_file_is_created_600_and_refused_if_loosened(self):
        os.environ.pop("VAST_API_KEY", None)
        config.write_api_key("secret-value")
        f = config.key_file()
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertEqual(config.read_api_key(), "secret-value")
        os.chmod(f, 0o644)
        with self.assertRaises(IaError):
            config.read_api_key()
        f.unlink()

    def test_price_cap_is_rounded_down(self):
        self.assertEqual(config.price_cap_usd(dict(CFG, max_price_per_hour=0.7999, currency="USD")), 0.799)
        with mock.patch.object(config, "usd_per_eur", return_value=1.082):
            self.assertEqual(config.price_cap_usd(dict(CFG, max_price_per_hour=0.70, currency="EUR")), 0.757)

    def test_vast_environment_is_scrubbed_of_ai_agent_markers(self):
        from ia import vast
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1", "AI_AGENT": "x", "VAST_API_KEY": "k"}):
            env = vast._scrubbed_env()
        self.assertNotIn("CLAUDECODE", env)
        self.assertNotIn("AI_AGENT", env)
        self.assertEqual(env["VAST_API_KEY"], "k")


class UpBase(unittest.TestCase):
    def setUp(self):
        FakeRemote.instances = []
        FakeRemote.probe = helpers.GOOD_PROBE
        for n in ("session.json", "ready_at", "stop-requested", "busy.pid"):
            (config.state_dir() / n).unlink(missing_ok=True)
        self.patches = [mock.patch.object(session.tunnel, "start"), mock.patch.object(session.tunnel, "stop"),
                        mock.patch.object(session, "_tool_test"), mock.patch.object(session, "_start_watcher"),
                        mock.patch.object(session.tunnel, "port_free", return_value=True)]
        self.m = [p.start() for p in self.patches]

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def up(self, vast, name="code", **kw):
        return session.up(CFG, name, yes=True, vast=vast, remote_cls=FakeRemote, sleep=lambda s: None, **kw)


class Up(UpBase):
    def test_happy_path(self):
        v = FakeVast()
        r = self.up(v)
        self.assertEqual(len(v.created), 1)
        self.assertEqual(v.destroyed, [])
        self.assertTrue(state.session()["ready"])
        self.m[0].assert_called_once()          # tunnel opened
        self.assertGreater(state.ready_at(), 0)
        b64 = v.created[0]["env"].split("IA_BOOT=")[1]
        self.assertNotIn("KEY", b64)            # only the boot script goes to the machine
        self.assertEqual(v.created[0]["label"], "self-hosted-ia-code")

    def test_refuses_when_an_instance_already_runs(self):
        v = FakeVast()
        v.live.append(dict(id=1, actual_status="running", label="self-hosted-ia-code"))
        with self.assertRaises(IaError):
            self.up(v)
        self.assertEqual(v.created, [])

    def test_nothing_is_rented_when_the_local_port_is_taken(self):
        v = FakeVast()
        with mock.patch.object(session.tunnel, "port_free", return_value=False), self.assertRaises(IaError) as cm:
            self.up(v)
        self.assertIn("8321", str(cm.exception))
        self.assertEqual(v.created, [])

    def test_non_conforming_machine_is_destroyed_and_next_one_tried(self):
        v = FakeVast()
        calls = {"n": 0}
        real = machine.evaluate

        def flaky(p, probe):
            calls["n"] += 1
            return real(p, probe.replace("vram_used_mib=3", "vram_used_mib=22000") if calls["n"] == 1 else probe)
        with mock.patch.object(machine, "evaluate", flaky):
            self.up(v)
        self.assertEqual(len(v.created), 2)
        self.assertEqual(len(v.destroyed), 1)       # the first one was destroyed immediately
        self.assertEqual(v.created[0]["offer"] != v.created[1]["offer"], True)
        log = (config.state_dir() / "machines.log").read_text().splitlines()
        self.assertFalse(json.loads(log[-2])["accepted"])
        self.assertTrue(json.loads(log[-1])["accepted"])

    def test_gives_up_after_two_machines_and_leaves_nothing_running(self):
        v = FakeVast()
        FakeRemote.probe = helpers.GOOD_PROBE.replace("vram_used_mib=3", "vram_used_mib=22000")
        with self.assertRaises(IaError):
            self.up(v)
        self.assertEqual(len(v.created), 2)
        self.assertEqual(v.live, [])

    def test_ctrl_c_destroys_the_instance(self):
        v = FakeVast()
        with mock.patch.object(session, "_wait_ssh", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.up(v)
        self.assertEqual(v.live, [])
        self.assertEqual(len(v.destroyed), 1)

    def test_unexpected_error_after_creation_destroys_the_instance(self):
        v = FakeVast()
        with mock.patch.object(session, "_start_engine", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.up(v)
        self.assertEqual(v.live, [])

    def test_creation_refused_by_vast_moves_to_next_machine(self):
        v = FakeVast(create_ok=False)
        with self.assertRaises(IaError):
            self.up(v)
        self.assertEqual(v.live, [])

    def test_big_profile_waits_for_the_green_light(self):
        v = FakeVast(offers_list=[dict(o, cpu_ram=300000, cpu_name="AMD EPYC 9654", pcie_bw=25, cpu_cores_effective=48, inet_down=8000) for o in helpers.offers()])
        self.up(v, "big")
        cmds = FakeRemote.instances[0].commands
        self.assertIn("touch /workspace/dl/GO", cmds)
        self.assertLess(cmds.index("touch /workspace/dl/GO"), [i for i, c in enumerate(cmds) if c.startswith("du -sc")][0])

    def test_slow_machine_is_replaced_once(self):
        v = FakeVast()
        FakeRemote.dl_polls = 100
        real_time = time.time
        clock = {"t": real_time()}

        def fake_time():
            clock["t"] += 20          # every poll "takes" 20 s
            return clock["t"]
        # each poll adds 6 GB per poll but also 3 s*20: the measured speed is ~0.3 GB/s -> not slow; make it slow:
        with mock.patch.object(session.time, "time", fake_time):
            with mock.patch.object(FakeRemote, "run", autospec=True) as run:
                def r(self, command, *, stdin=None, timeout=60):
                    if command.startswith("du -sc"):
                        self.polls += 1
                        return 0, str(200_000_000 + self.polls * 1_000_000), ""   # 50 KB/s: hopeless
                    if "test -f" in command:
                        return 1, "", ""
                    return 0, "", ""
                run.side_effect = r
                with self.assertRaises(IaError):
                    self.up(v)
        self.assertEqual(v.live, [])
        self.assertEqual(len(v.created), 2)   # the slow one was replaced once, then the second try also gave up


class NothingLeftBilled(UpBase):
    """Failures of Vast or of the terminal during a start must never leave a machine billed in silence."""

    def test_refused_destruction_is_said_and_no_other_machine_is_rented(self):
        v = FakeVast()
        v.destroy = lambda iid: False
        FakeRemote.probe = helpers.GOOD_PROBE.replace("vram_used_mib=3", "vram_used_mib=22000")
        with self.assertRaises(session.StillBilled) as c:
            self.up(v)
        self.assertIn("5000", str(c.exception))
        self.assertEqual(len(v.created), 1)
        self.assertTrue(state.session()["condemned"])
        self.m[3].assert_called()                 # the watcher keeps trying

    def test_destruction_is_retried(self):
        v, real, n = FakeVast(), None, []
        real = v.destroy
        v.destroy = lambda iid: (n.append(iid), len(n) >= 3 and real(iid))[1]
        with mock.patch.object(session, "_wait_ssh", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.up(v)
        self.assertEqual(v.live, [])
        self.assertEqual(state.session(), {})

    def test_lost_creation_answer_does_not_rent_a_second_machine(self):
        v = FakeVast()
        real = v.create
        v.create = lambda *a: (real(*a), None)[1]
        self.up(v)
        self.assertEqual([i["id"] for i in v.live], [5000])
        self.assertEqual(state.session()["instance"], 5000)

    def test_a_second_up_cannot_rent_while_the_first_one_is_asking(self):
        v = FakeVast()

        def answer(question):
            if v.created:
                return "n"
            try:
                self.up(v)          # second terminal, while the first one waits for its answer
            except IaError:
                pass
            return "n"
        with mock.patch("builtins.input", answer):
            session.up(CFG, "code", vast=v, remote_cls=FakeRemote, sleep=lambda s: None)
        self.assertEqual(v.created, [])

    def test_a_second_up_cannot_rent_while_the_first_one_is_looking_for_a_machine(self):
        v = FakeVast()
        real = v.instances
        second = []

        def instances():
            listed = real()
            if not second:
                second.append("started")
                try:
                    self.up(v)          # second terminal, during the first one's network calls
                except IaError:
                    second.append("refused")
            return listed
        v.instances = instances
        self.up(v)
        self.assertEqual(len(v.created), 1)
        self.assertEqual(second, ["started", "refused"])

    def test_interruption_during_the_creation_call(self):
        v = FakeVast()
        real = v.create

        def create(*a):
            real(*a)
            raise KeyboardInterrupt
        v.create = create
        with self.assertRaises(KeyboardInterrupt):
            self.up(v)
        self.assertEqual(v.live, [])

    def test_closed_terminal_or_kill_destroys_the_machine(self):
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            v = FakeVast()
            before = signal.getsignal(sig)
            with mock.patch.object(session, "_wait_ssh", side_effect=lambda *a: os.kill(os.getpid(), sig)), \
                    mock.patch("sys.stderr", mock.Mock(write=mock.Mock(side_effect=OSError("terminal gone")))):
                with self.assertRaises(KeyboardInterrupt):
                    self.up(v)
            self.assertEqual(v.live, [], sig)
            self.assertEqual(signal.getsignal(sig), before)

    def test_stop_requested_during_the_download_ends_the_start(self):
        v = FakeVast()
        polls = []

        def run(remote, command, *, stdin=None, timeout=60):
            if command == "test -f /workspace/dl/OK":
                polls.append(1)
                state.stop_flag(True)          # `ia down` in another terminal
                if len(polls) > 5:
                    return 0, "", ""
                return 1, "", ""
            return 1, "", ""
        with mock.patch.object(FakeRemote, "run", run), self.assertRaises(IaError) as cm:
            self.up(v)
        self.assertIn("Stop requested", str(cm.exception))
        self.assertEqual(len(polls), 1)
        self.assertEqual(v.live, [])
        state.stop_flag(False)

    def test_watcher_starts_as_soon_as_the_machine_exists(self):
        v = FakeVast()
        with mock.patch.object(session, "_wait_running", side_effect=lambda *a: self.m[3].assert_called_once() or ("203.0.113.7", 40022)):
            self.up(v)


class Guard(unittest.TestCase):
    def setUp(self):
        for n in ("session.json", "ready_at", "guard-failures", "busy.pid", "guard.log"):
            (config.state_dir() / n).unlink(missing_ok=True)
        self.now = 1_000_000_000
        self.v = FakeVast()
        self.v.live = [dict(id=7, actual_status="running", start_date=self.now - 3 * 3600, label="self-hosted-ia-code")]
        state.save_session(instance=7, profile="code", ip="203.0.113.7", port=40022, ready=True)
        (config.state_dir() / "ready_at").write_text(str(self.now - 3 * 3600))
        self.tp = mock.patch.object(guard.tunnel, "stop")
        self.tp.start()

    def tearDown(self):
        self.tp.stop()

    def check(self, probe, **kw):
        FakeRemote.idle_probe = probe
        return guard.check(dict(CFG, **kw), self.v, FakeRemote, now=self.now)

    def test_recent_activity_keeps_the_machine(self):
        r = self.check(f"0 {self.now - 5 * 60}")
        self.assertTrue(r.startswith("idle 5/15"), r)
        self.assertEqual(self.v.destroyed, [])

    def test_fifteen_idle_minutes_destroys(self):
        r = self.check(f"0 {self.now - 16 * 60}")
        self.assertTrue(r.startswith("destroyed"), r)
        self.assertEqual(self.v.destroyed, [7])

    def test_gpu_busy_is_never_cut_even_after_a_long_silence(self):
        r = self.check(f"1 {self.now - 5 * 3600}")
        self.assertEqual(r, "working")
        self.assertEqual(self.v.destroyed, [])

    def test_idle_threshold_is_configurable(self):
        r = self.check(f"0 {self.now - 6 * 60}", idle_minutes=5)
        self.assertTrue(r.startswith("destroyed"), r)

    def test_never_used_falls_back_on_ready_time(self):
        r = self.check("0 0")           # ready 3 h ago, never used
        self.assertTrue(r.startswith("destroyed"), r)

    def test_session_hard_limit_destroys_even_when_busy_or_used(self):
        self.v.live[0]["start_date"] = self.now - 13 * 3600
        r = self.check(f"1 {self.now}", max_session_hours=12)
        self.assertTrue(r.startswith("destroyed"), r)

    def test_silent_machine_is_destroyed_after_five_probes(self):
        res = [self.check("garbage") for _i in range(5)]
        self.assertEqual(res[:4], ["silent-probe 1/5", "silent-probe 2/5", "silent-probe 3/5", "silent-probe 4/5"])
        self.assertTrue(res[4].startswith("destroyed"))

    def test_nothing_is_touched_while_up_is_running(self):
        state.busy(True)
        try:
            self.assertEqual(self.check(f"0 {self.now - 999 * 60}"), "busy")
        finally:
            state.busy(False)
        self.assertEqual(self.v.destroyed, [])

    def test_killed_start_is_destroyed_at_once(self):
        state.save_session(instance=7, profile="code")     # `up` died (kill -9): never ready, no busy pid
        self.assertEqual(self.check("0 0"), "destroyed: start interrupted")
        self.assertEqual(self.v.live, [])

    def test_refused_destruction_is_retried_until_it_works(self):
        real, self.v.destroy = self.v.destroy, lambda iid: False
        self.assertTrue(self.check(f"0 {self.now - 16 * 60}").startswith("destroy-failed"))
        self.v.destroy = real
        self.assertTrue(self.check(f"1 {self.now}").startswith("destroyed"))
        self.assertEqual(self.v.live, [])
        self.assertEqual(state.session(), {})

    def test_stopped_instance_is_destroyed_after_20_minutes(self):
        self.v.live[0]["actual_status"] = "exited"
        r = self.check("0 0")
        self.assertTrue(r.startswith("destroyed"), r)

    def test_dry_run_destroys_nothing(self):
        FakeRemote.idle_probe = f"0 {self.now - 60 * 60}"
        r = guard.check(CFG, self.v, FakeRemote, dry_run=True, now=self.now)
        self.assertTrue(r.startswith("would-destroy"), r)
        self.assertEqual(self.v.destroyed, [])

    def test_no_instance_closes_the_tunnel(self):
        self.v.live = []
        self.assertEqual(self.check("0 0"), "none")


class Down(unittest.TestCase):
    def test_down_destroys_everything_and_reports(self):
        v = FakeVast()
        v.live = [dict(id=1, gpu_name="A", dph_total=0.3, label="self-hosted-ia-code"), dict(id=2, gpu_name="B", dph_total=0.4, label="self-hosted-ia-chat")]
        with mock.patch.object(session.tunnel, "stop"):
            rc = session.down(v, yes=True)
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(v.destroyed), [1, 2])
        self.assertTrue(state.stop_flag())     # tells a start in progress to stop
        state.stop_flag(False)

    def test_answering_no_does_not_stop_a_start_in_progress(self):
        state.stop_flag(False)
        v = FakeVast()
        v.live = [dict(id=1, gpu_name="A", dph_total=0.3, label="self-hosted-ia-code")]
        with mock.patch("builtins.input", return_value="n"):
            self.assertEqual(session.down(v), 1)
        self.assertFalse(state.stop_flag())
        self.assertEqual(v.destroyed, [])

    def test_a_machine_rented_while_the_question_was_open_is_destroyed_too(self):
        state.stop_flag(False)
        v = FakeVast()
        v.live = [dict(id=1, gpu_name="A", dph_total=0.3, label="self-hosted-ia-code")]

        def answer(question):
            v.live = [dict(id=2, gpu_name="B", dph_total=0.4, label="self-hosted-ia-code")]
            return "y"
        with mock.patch("builtins.input", answer), mock.patch.object(session.tunnel, "stop"):
            self.assertEqual(session.down(v), 0)
        self.assertEqual(v.live, [])
        self.assertTrue(state.stop_flag())
        state.stop_flag(False)

    def test_yes_stops_a_start_even_when_the_list_is_unavailable(self):
        state.stop_flag(False)
        v = FakeVast()
        v.instances = mock.Mock(side_effect=IaError("Vast.ai error"))
        with self.assertRaises(IaError):
            session.down(v, yes=True)
        self.assertTrue(state.stop_flag())
        state.stop_flag(False)


class ForeignInstances(unittest.TestCase):
    """Other instances of the Vast.ai account (not created by ia) must never be touched."""

    def setUp(self):
        for n in ("session.json", "ready_at", "stop-requested", "busy.pid"):
            (config.state_dir() / n).unlink(missing_ok=True)

    def test_guard_ignores_foreign_instances_even_old_and_idle(self):
        v = FakeVast()
        v.live = [dict(id=99, actual_status="running", start_date=0, label="my-training-run")]
        with mock.patch.object(guard.tunnel, "stop"):
            self.assertEqual(guard.check(CFG, v, FakeRemote, now=10**9), "none")
        self.assertEqual(v.destroyed, [])

    def test_a_label_starting_with_ia_is_not_ours(self):
        v = FakeVast()
        v.live = [dict(id=98, actual_status="running", start_date=0, gpu_name="Z", dph_total=1, label="ia-code")]
        with mock.patch.object(session.tunnel, "stop"), mock.patch.object(guard.tunnel, "stop"):
            self.assertEqual(guard.check(CFG, v, FakeRemote, now=10**9), "none")
            session.down(v, yes=True)
        self.assertEqual(v.destroyed, [])
        state.stop_flag(False)

    def test_down_leaves_foreign_instances_unless_asked(self):
        v = FakeVast()
        v.live = [dict(id=99, gpu_name="Z", dph_total=1, label="my-training-run"), dict(id=1, gpu_name="A", dph_total=0.3, label="self-hosted-ia-code")]
        with mock.patch.object(session.tunnel, "stop"):
            session.down(v, yes=True)
        self.assertEqual(v.destroyed, [1])
        with mock.patch.object(session.tunnel, "stop"):
            session.down(v, yes=True, everything=True)
        self.assertEqual(sorted(v.destroyed), [1, 99])
        state.stop_flag(False)

    def test_up_is_not_blocked_by_a_foreign_instance(self):
        v = FakeVast()
        v.live = [dict(id=99, actual_status="running", label="other")]
        with mock.patch.object(session.tunnel, "start"), mock.patch.object(session.tunnel, "stop"), \
                mock.patch.object(session, "_tool_test"), mock.patch.object(session, "_start_watcher"):
            session.up(CFG, "code", yes=True, vast=v, remote_cls=FakeRemote, sleep=lambda s: None)
        self.assertEqual(len(v.created), 1)
        self.assertNotIn(99, v.destroyed)


class Engines(UpBase):
    """Ollama engine, featured profiles, engine override."""

    def test_featured_profiles_load_and_ollama_gets_enough_disk(self):
        allp = profiles.load_all()
        for n in ("uncensored-code", "uncensored-xl", "uncensored-xl-q3"):
            self.assertIn(n, allp)
        u = allp["uncensored-code"]
        self.assertEqual(u["engine"], "ollama")
        self.assertGreaterEqual(u["requirements"]["disk_gb"], int(2 * u["size_gb"]) + 10)   # file + Ollama copy
        self.assertEqual(u["requirements"]["gpu_ram_gb"], 38)

    def test_switching_to_the_fallback_does_not_use_up_a_machine(self):
        v = FakeVast()
        real = chooser.choose

        def choose(vast, p, cap, exclude=()):
            if p["name"] == "uncensored-xl":
                return None, 0
            return real(vast, profiles.get("code"), cap, exclude)
        FakeRemote.probe = helpers.GOOD_PROBE.replace("vram_used_mib=3", "vram_used_mib=22000")
        with mock.patch.object(chooser, "choose", choose), self.assertRaises(IaError):
            self.up(v, "uncensored-xl")
        self.assertEqual(len(v.created), 2)
        self.assertEqual(v.live, [])

    def test_engine_override_rules(self):
        q = profiles.get("uncensored-code", "llama.cpp")
        self.assertEqual(q["engine"], "llama.cpp")
        self.assertIn("--temp", q["server"]["args"])
        self.assertLess(q["requirements"]["disk_gb"], profiles.get("uncensored-code")["requirements"]["disk_gb"])
        self.assertEqual(profiles.get("code", "ollama")["engine"], "ollama")
        with self.assertRaises(IaError):
            profiles.get("chat", "ollama")            # split model: Ollama cannot import it
        with self.assertRaises(IaError):
            profiles.get("code", "nope")

    def test_ollama_commands_and_boot_script(self):
        p = profiles.get("uncensored-code")
        cfg = config.load()
        boot = bootgen.boot_script(p, cfg)
        self.assertIn("ollama-linux-amd64.tar.zst", boot)
        self.assertNotIn("llama-server", boot)
        self.assertEqual(subprocess.run(["bash", "-n"], input=boot, text=True, capture_output=True).returncode, 0)
        self.assertIn("OLLAMA_CONTEXT_LENGTH=131072", bootgen.server_command(p, 8))
        self.assertIn("OLLAMA_KEEP_ALIVE=-1", bootgen.server_command(p, 8))
        mf = bootgen.modelfile(p)
        self.assertIn("FROM /workspace/models/", mf)
        self.assertIn("PARAMETER temperature 0.7", mf)
        self.assertIn("ollama create ia", bootgen.ollama_create(p))
        # llama.cpp profiles still install llama.cpp, not Ollama
        self.assertIn("llama-server", bootgen.boot_script(profiles.get("code"), cfg))

    def test_ollama_options_must_be_numbers(self):
        bad = dict(description="x", engine="ollama", model=dict(main="a.gguf", files=[dict(url="https://x/a.gguf", sha256="0" * 64, size_gb=1)]),
                   requirements=dict(gpu_ram_gb=8, disk_gb=20), server=dict(options={"temperature": "0.7; rm -rf /"}))
        with self.assertRaises(IaError):
            profiles._validate("bad", bad)

    def test_up_with_ollama_engine_runs_create_and_preload(self):
        v = FakeVast()
        FakeRemote.probe = helpers.GOOD_PROBE.replace("vram_total_mib=24576", "vram_total_mib=49140")
        self.up(v, "uncensored-code")
        cmds = " | ".join(FakeRemote.instances[-1].commands)
        self.assertIn("ollama serve", cmds)
        self.assertIn("ollama create ia", cmds)
        self.assertIn("keep_alive", cmds)
        self.assertTrue(state.session()["ready"])
        self.assertGreaterEqual(v.created[0]["disk"], 113)


class WebSearchAndClaude(unittest.TestCase):
    def test_mcp_protocol_and_search_formatting(self):
        from ia import mcp_search
        r = mcp_search.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(r["result"]["serverInfo"]["name"], "ia-search")
        self.assertIsNone(mcp_search.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(mcp_search.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"][0]["name"], "web_search")
        self.assertIn("error", mcp_search.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "other"}}))

        class Resp:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, *a): return json.dumps({"results": [{"title": "T", "url": "https://e.x", "content": "C" * 900}], "answers": ["42"]}).encode()
        seen = {}

        def opener(url, timeout):
            seen["url"] = url
            return Resp()
        with mock.patch.dict(os.environ, {"IA_SEARCH_URL": "http://127.0.0.1:8890/"}):
            out = mcp_search.search({"query": "a b&c", "count": 3}, opener=opener)
        self.assertTrue(seen["url"].startswith("http://127.0.0.1:8890/search?q=a+b%26c&format=json"))
        self.assertIn("untrusted", out)
        self.assertIn("Direct answer: 42", out)
        self.assertLess(len(out), 1200)               # snippets are cut
        with mock.patch.dict(os.environ, {"IA_SEARCH_URL": "file:///etc/passwd"}):
            self.assertIn("not configured", mcp_search.search({"query": "x"}))   # only http(s) is ever contacted

    def test_claude_environment_never_carries_real_keys_and_uses_own_config(self):
        from ia import claude
        helpers.temp_home()
        state.save_session(instance=1, profile="code", ready=True, ip="1.2.3.4", port=22)
        cfg = dict(config.load(), search_url="http://127.0.0.1:8890")
        leak = {"ANTHROPIC_API_KEY": "sk-ant-REAL", "CLAUDE_CODE_OAUTH_TOKEN": "tok", "AI_AGENT": "x", "HOME": os.environ.get("HOME", "/")}
        with mock.patch.dict(os.environ, leak), mock.patch.object(claude.tunnel, "is_up", return_value=True), \
                mock.patch.object(claude, "find_claude", return_value="/usr/bin/claude"):
            argv, env = claude.prepare(cfg, extra=["-c"])
        self.assertEqual(env["ANTHROPIC_API_KEY"], "")
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", env)
        self.assertNotIn("AI_AGENT", env)
        self.assertEqual(env["ANTHROPIC_BASE_URL"], f"http://127.0.0.1:{cfg['local_port']}")
        self.assertEqual(env["DISABLE_TELEMETRY"], "1")
        self.assertTrue(env["CLAUDE_CONFIG_DIR"].startswith(str(config.config_dir())))
        self.assertNotIn("--dangerously-skip-permissions", argv)       # off unless asked
        self.assertIn("--mcp-config", argv)
        self.assertEqual(argv[-1], "-c")
        self.assertEqual(argv[argv.index("--model") + 1], "ia")
        self.assertIn("WebSearch", (config.config_dir() / "claude" / "settings.json").read_text())
        with mock.patch.object(claude.tunnel, "is_up", return_value=True), mock.patch.object(claude, "find_claude", return_value="/usr/bin/claude"):
            argv2, _env2 = claude.prepare(dict(cfg, search_url=""), auto_approve=True)
        self.assertIn("--dangerously-skip-permissions", argv2)
        self.assertNotIn("--mcp-config", argv2)

    def test_claude_with_a_forwarded_port_needs_no_local_session_and_refuses_remote_urls(self):
        from ia import claude
        helpers.temp_home()
        with mock.patch.object(claude, "find_claude", return_value="/usr/bin/claude"):
            argv, env = claude.prepare(config.load(), url="http://127.0.0.1:8321", model="m")
            self.assertEqual(env["ANTHROPIC_BASE_URL"], "http://127.0.0.1:8321")
            self.assertEqual(argv[argv.index("--model") + 1], "m")
            for bad in ("http://203.0.113.9:8321", "https://evil.example", "http://127.0.0.1.evil.example"):
                with self.assertRaises(IaError):
                    claude.prepare(config.load(), url=bad)

    def test_claude_options_go_to_claude_code_and_other_commands_stay_strict(self):
        from ia import cli
        for argv, expected in ((["-c"], ["-c"]), (["-r", "abc"], ["-r", "abc"]), (["--url", "http://127.0.0.1:1", "-c"], ["-c"]),
                               (["-c", "--url", "http://127.0.0.1:1"], ["-c"])):
            with mock.patch.object(cli, "cmd_claude", return_value=0) as run, self.assertRaises(SystemExit) as stop:
                cli.main(["claude"] + argv)
            self.assertEqual(stop.exception.code, 0)
            self.assertEqual(run.call_args[0][0].args, expected)
        with self.assertRaises(SystemExit) as stop:
            cli.main(["up", "--bogus"])
        self.assertEqual(stop.exception.code, 2)

    def test_claude_needs_a_running_model(self):
        from ia import claude
        helpers.temp_home()
        with self.assertRaises(IaError):
            claude.prepare(config.load())


class Customize(unittest.TestCase):
    """`ia config` and `ia profile new`: personal settings without editing files by hand."""

    def run_cli(self, *args):
        from ia import cli
        try:
            cli.main(list(args))
        except SystemExit as e:
            return e.code or 0
        return 0

    def test_config_set_and_validation(self):
        helpers.temp_home()
        if True:
            self.assertEqual(self.run_cli("config", "idle_minutes", "30"), 0)
            self.assertEqual(config.load()["idle_minutes"], 30)
            self.run_cli("config", "max_price_per_hour", "0,5")
            self.assertEqual(config.load()["max_price_per_hour"], 0.5)
            self.run_cli("config", "currency", "eur")
            self.assertEqual(config.load()["currency"], "EUR")
            for bad in (("idle_minutes", "abc"), ("idle_minutes", "-5"), ("nope", "1"), ("currency", "GBP"), ("language", "xx")):
                self.assertNotEqual(self.run_cli("config", *bad), 0, bad)
            self.assertEqual(config.load()["idle_minutes"], 30)

    def test_init_asks_the_price_in_the_currency_being_set(self):
        from ia import cli
        helpers.temp_home()
        config.ssh_key_file().write_text("k")
        config.ssh_key_file().with_name("id_ed25519.pub").write_text("ssh-ed25519 AAAA ia")
        fake = mock.Mock()
        fake.whoami.return_value = {"credit": 5}
        fake.register_ssh_key.return_value = (True, "")
        questions = []

        def answer(question):
            questions.append(question)
            return "0.5"
        with mock.patch.object(cli, "_vast", return_value=fake), mock.patch("builtins.input", answer), \
                mock.patch("sys.stdin") as stdin, mock.patch.dict(os.environ, {"VAST_API_KEY": "k"}):
            stdin.isatty.return_value = True
            self.assertEqual(self.run_cli("init", "--currency", "EUR", "--lang", "en"), 0)
        self.assertIn("(in EUR)", questions[0])
        self.assertEqual(config.load()["currency"], "EUR")

    def test_profile_new_creates_a_loadable_copy_and_never_overwrites(self):
        helpers.temp_home()
        if True:
            self.assertEqual(self.run_cli("profile", "new", "mine", "--from", "code"), 0)
            f = config.config_dir() / "profiles" / "mine.toml"
            self.assertTrue(f.exists())
            self.assertIn("mine", profiles.load_all())
            import re
            f.write_text(re.sub(r"gpu_ram_gb\s*=\s*\d+", "gpu_ram_gb = 16", f.read_text()))
            self.assertEqual(profiles.get("mine")["requirements"]["gpu_ram_gb"], 16)
            self.assertNotEqual(self.run_cli("profile", "new", "mine"), 0)
            self.assertEqual(profiles.get("mine")["requirements"]["gpu_ram_gb"], 16)   # not overwritten
            for bad in ("bad name", "../x", "a/b"):
                self.assertNotEqual(self.run_cli("profile", "new", bad), 0, bad)


class Cli(unittest.TestCase):
    def test_init_refuses_a_currency_it_cannot_convert(self):
        from ia import cli
        parser = cli.build_parser()
        self.assertEqual(parser.parse_args(["init", "--currency", "eur"]).currency, "EUR")
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit) as cm:
            parser.parse_args(["init", "--currency", "jpy"])
        self.assertEqual(cm.exception.code, 2)

    def test_max_price_cannot_exceed_the_configured_cap(self):
        from ia import cli
        config.save(dict(config.DEFAULTS, max_price_per_hour=0.5))
        with self.assertRaises(SystemExit) as cm:
            cli.main(["up", "code", "--max-price", "2", "-y"])
        self.assertEqual(cm.exception.code, 1)


if __name__ == "__main__":
    unittest.main()


class SshOptions(unittest.TestCase):
    """`ssh -G` parses the options without connecting: a typo in an option would fail here, not on a paid machine."""

    def test_remote_and_tunnel_options_are_valid(self):
        from ia import remote
        r = remote.Remote("203.0.113.7", 40022)
        argv = r.base()
        out = subprocess.run(["ssh", "-G", *argv[2:-1], argv[-1]], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("stricthostkeychecking accept-new", out.stdout)
        self.assertIn("identitiesonly yes", out.stdout)
        for must in ("batchmode yes", "forwardagent no", "passwordauthentication no", "identitiesonly yes"):
            self.assertIn(must, out.stdout)
        out = subprocess.run(["ssh", "-G", *tunnel._opts(40022), "-S", "/tmp/x.sock", "-L", "127.0.0.1:8321:127.0.0.1:21434", "root@203.0.113.7"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("exitonforwardfailure yes", out.stdout)
        self.assertIn("localforward [127.0.0.1]:8321 [127.0.0.1]:21434", out.stdout)


class Tunnel(unittest.TestCase):
    def test_a_control_socket_left_by_a_crash_is_removed_before_opening(self):
        config.ensure_dirs()
        ctl = config.state_dir() / "tunnel.sock"
        ctl.write_text("")
        seen = []

        def run(cmd, **kw):
            if "-f" in cmd:
                seen.append(ctl.exists())
                return 0, "", ""
            return 255, "", "Control socket connect: Connection refused"
        with mock.patch.object(tunnel, "run", run), mock.patch.object(tunnel, "port_free", return_value=True):
            tunnel.start("203.0.113.7", 40022, 8321)
        self.assertEqual(seen, [False])
