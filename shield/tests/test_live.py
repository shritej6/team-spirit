"""The commands status, apply and undo on a real nginx, with planted faults.
Needs root: run scripts/test-shield.sh

Tests with a Load also check that no open connection is lost."""
import os
import shutil
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import linux  # noqa: E402
from bench import SHIELD, Load, Nginx, wait_for  # noqa: E402
from nginx import HOME, MAGIC, PARTS, Server  # noqa: E402
from probe import CLASSIC, NEW, accepted, chosen  # noqa: E402


@linux.only
class Live(unittest.TestCase):
    def nginx(self, **settings):
        server = Nginx(**settings)
        self.addCleanup(server.close)
        self.at = ("127.0.0.1", server.port)
        return server

    def ok(self, server, command, state, *more):
        """The command must work, and say this state. Returns its reply."""
        code, reply = server.shield(command, *more)
        self.assertEqual((code, reply.get("state")), (0, state), reply)
        return reply

    def refused(self, server, reason, *more):
        """`apply` must refuse for this reason, and new clients must get the old key exchange."""
        code, reply = server.shield("apply", *more)
        self.assertEqual(code, 1, reply)
        self.assertIn(reason, reply["error"])
        self.assertEqual({chosen(self.at) for _ in range(8)}, {"X25519"})

    def test_apply_and_undo_under_load(self):
        server = self.nginx()
        before, workers = accepted(self.at), server.workers()
        load = Load(server)
        self.ok(server, "status", "old")
        self.ok(server, "apply", "new")
        self.assertEqual(accepted(self.at), [NEW] + before)
        self.assertGreaterEqual(self.ok(server, "status", "new")["connections"], 50)
        time.sleep(0.5)
        self.ok(server, "undo", "old")
        self.assertEqual(accepted(self.at), before)
        time.sleep(0.2)
        got = load.stop()
        print("\nunder load:", got)
        self.assertEqual(got["error_count"], 0, got["errors"])
        self.assertGreater(got["old_answers_min"], 10)
        for kind, group in [("modern", NEW), ("modern", "X25519"), ("modern-second-name", NEW),
                            ("classic", "X25519"), ("p384-second-name", "CurveP384"), ("tls12", "X25519")]:
            self.assertGreater(got["new"].get(f"{kind} {group}", 0), 0, (kind, group))
        self.assertEqual(server.workers(), workers, "nginx was restarted")

    def test_commands_can_be_repeated(self):
        server = self.nginx()
        for command, state in [("undo", "old"), ("apply", "new"), ("apply", "new"),
                               ("undo", "old"), ("undo", "old"), ("apply", "new")]:
            self.ok(server, command, state)

    def test_after_an_upgrade_that_was_killed_while_it_wrote_its_control_file(self):
        server = self.nginx()
        for number, left in enumerate((b"", struct.pack("II", MAGIC, 0)), 1):
            home = Server(server.pid).base / str(number)
            home.mkdir(parents=True)
            (home / "control").write_bytes(left)
            self.ok(server, "status", "old")
            self.ok(server, "undo", "old")
        self.ok(server, "apply", "new")
        self.ok(server, "undo", "old")

    def test_new_workers_follow_the_switch(self):
        # malloc's own checks abort a worker that frees a moved table wrongly.
        server = self.nginx(env={"LD_PRELOAD": "libc_malloc_debug.so.0",
                                 "GLIBC_TUNABLES": "glibc.malloc.check=3"})
        self.ok(server, "apply", "new")
        for state in ("new", "old", "new"):
            self.ok(server, {"new": "apply", "old": "undo"}[state], state)
            before = server.workers()
            server.signal("HUP")
            wait_for(lambda: len(server.workers()) == 2 and not set(before) & set(server.workers()))
            self.ok(server, "status", state)
        dead = server.workers()[0]
        os.kill(dead, 9)
        wait_for(lambda: len(server.workers()) == 2 and dead not in server.workers())
        self.ok(server, "status", "new")
        server.end("QUIT")
        log = server.log()
        self.assertEqual(log.count("exited on signal"), 1, log)   # only the one we killed
        self.assertIn("exited with code 0", log)

    def test_restart_goes_back_to_old(self):
        server = self.nginx()
        self.ok(server, "apply", "new")
        server.end()
        server.start()
        self.ok(server, "status", "old")

    def test_keeps_a_narrow_list_narrow(self):
        server = self.nginx(extra="ssl_ecdh_curve X25519:secp384r1;")
        self.ok(server, "apply", "new")
        self.assertEqual(accepted(self.at), [NEW, "X25519", "P-384"])

    def test_a_server_that_only_takes_p384(self):
        server = self.nginx(extra="ssl_ecdh_curve secp384r1;")
        self.ok(server, "status", "old")
        self.ok(server, "apply", "new")
        self.assertEqual(accepted(self.at), [NEW, "P-384"])
        self.ok(server, "undo", "old")
        self.assertEqual(accepted(self.at), ["P-384"])

    def test_refuses_other_groups_once_upgraded(self):
        server = self.nginx()
        groups = self.ok(server, "apply", "new")["groups"]
        self.ok(server, "apply", "new", "--groups", ":".join(groups))
        code, reply = server.shield("apply", "--groups", f"{NEW}:X25519")
        self.assertEqual((code, reply), (1, {"error": "nginx is already upgraded, with other groups"}))
        self.assertEqual(accepted(self.at), groups)

    # Planted faults. Each one must be refused and leave nginx serving.
    def test_refuses_wrong_builds(self):
        server = self.nginx()
        load = Load(server, old=20, churn=1)
        for fault, reason in [("version", "OpenSSL version is not supported"),
                              ("layout", "group table was not recognised"),
                              ("provider", "the files crash when loaded"),
                              ("agent", "the files crash when loaded")]:
            with self.subTest(fault):
                self.refused(server, reason, "--build", SHIELD / "build/faults" / fault)
        self.assertFalse(list(HOME.glob(f"{server.pid}-*/*")))
        self.refused(server, "a requested group is unknown", "--groups", f"{NEW}:nonsense")
        self.ok(server, "apply", "new")           # and a good build still works
        got = load.stop()
        self.assertEqual(got["error_count"], 0, got["errors"])

    def test_refuses_a_folder_that_forbids_libraries(self):
        server = self.nginx()
        HOME.mkdir(parents=True, exist_ok=True)
        subprocess.run(["mount", "-t", "tmpfs", "-o", "noexec", "tmpfs", HOME], check=True)
        try:
            self.refused(server, "the agent did not load: ")
        finally:
            subprocess.run(["umount", HOME], check=True)
        self.ok(server, "apply", "new")

    def test_a_missing_part_is_refused_and_leaves_nothing(self):
        server = self.nginx()
        for part in PARTS:
            build = server.home / f"without-{part}"
            shutil.copytree(SHIELD / "build", build, ignore=lambda folder, names, part=part: [
                n for n in names if n not in PARTS or n == part])
            with self.subTest(part):
                self.refused(server, f"{part} is not built", "--build", build)
        self.assertFalse(list(HOME.glob(f"{server.pid}-*")))

    def test_says_that_it_needs_root(self):
        server = self.nginx()
        # Loaded first: another user may not be able to read the checkout.
        done = subprocess.run([sys.executable, "-c", "import os, sys; sys.path.insert(0, sys.argv.pop(1));"
                               "import shield; os.setuid(65534); sys.exit(shield.main())",
                               SHIELD, "status", "--pid", str(server.pid)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("run as root", done.stdout)

    def test_agent_refuses_inside_nginx(self):
        """The same faults again, past the check that normally stops them."""
        server = self.nginx()
        load = Load(server, old=20, churn=1)
        control = server.home / "control"
        control.write_bytes(struct.pack("II248s", MAGIC, 1, f"{NEW}:X25519".encode()))
        # Workers may not read the checkout, so they get copies, as in real use.
        for name in ("faults/version/agent.so", "faults/layout/agent.so", "oqsprovider.so"):
            copy = server.home / name.replace("/", "-")
            shutil.copy(SHIELD / "build" / name, copy)
            copy.chmod(0o755)
        provider = server.home / "oqsprovider.so"
        for pid in [server.pid, *server.workers()]:
            for agent, reason in [("faults-version-agent.so", "OpenSSL version is not supported"),
                                  ("faults-layout-agent.so", "group table was not recognised")]:
                done = subprocess.run([SHIELD / "build/inject", str(pid), server.home / agent,
                                       control, provider], capture_output=True, text=True)
                self.assertEqual((done.returncode, done.stderr), (1, f"refused: {reason}\n"))
        self.assertEqual({chosen(self.at) for _ in range(8)}, {"X25519"})
        got = load.stop()
        self.assertEqual(got["error_count"], 0, got["errors"])

    def test_undoes_a_change_that_has_no_effect(self):
        server = self.nginx()
        self.refused(server, "still use the old key exchange", "--groups", "X25519:P-256")
        self.assertEqual(server.shield("status")[1]["state"], "old")

    def test_refuses_a_server_without_tls13(self):
        code, reply = self.nginx(protocols="TLSv1.2").shield("apply")
        self.assertEqual((code, reply), (1, {"error": "no listening port speaks TLS 1.3"}))

    def test_refuses_a_process_that_is_not_nginx(self):
        server = self.nginx()
        server.pid, real = 1, server.pid
        code, reply = server.shield("apply")
        server.pid = real
        self.assertEqual((code, reply["error"]), (1, "process 1 is not nginx"))


@linux.only
class Probe(unittest.TestCase):
    def test_names_every_classic_group(self):
        server = Nginx()
        self.addCleanup(server.close)
        self.assertEqual(accepted(("127.0.0.1", server.port)), list(CLASSIC))


if __name__ == "__main__":
    unittest.main()
