"""The shield after a real update of libc and OpenSSL under a running nginx.
Runs as root in a container that tests/updates.sh prepared: see library.yml."""
import json
import os
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import linux  # noqa: E402
import test_killed  # noqa: E402  (it also makes demo/upgrade known)
from bench import HOME, SHIELD, Load, Nginx, wait_for  # noqa: E402

from test_library import Elf  # noqa: E402

import judge  # noqa: E402
import mission  # noqa: E402
from nginx import Server  # noqa: E402
from probe import NEW, accepted, chosen  # noqa: E402

DEBS = Path("/debs")  # old/ and new/ packages, which updates.sh fetched
FILES = {"libc": ["ld-linux-x86-64.so.2", "libc.so.6"], "openssl": ["libcrypto.so.3", "libssl.so.3"]}


def install(age, *which):
    """A package update, by Ubuntu's own packages and their scripts."""
    subprocess.run(["dpkg", "-i", *(str(deb) for name in which for deb in sorted((DEBS / age / name).glob("*.deb")))],
                   check=True, capture_output=True, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})


def deleted(pid):
    """The libraries that a process uses and the disk no longer has."""
    return sorted(set(re.findall(r"/([^/\s]+\.so[.\d]*) \(deleted\)", Path(f"/proc/{pid}/maps").read_text())))


def one(number, file, late):
    """One nginx with customers from before the update. The upgrade that is
    killed comes when a line is read, which is after the update."""
    server = Nginx()
    try:
        customers = mission.Customers(Server(server.pid))
        customers.ask_before()
        print("ready", flush=True)
        input()
        was = deleted(server.pid)
        known = json.loads(Path(file).read_text())
        passed, note = mission.future(customers, server.pid, known, int(number), "now", float(late))
        print(json.dumps([passed, note, was]), flush=True)
    finally:
        server.close()


class Waiting:
    """`one`, in a process that sees no other server's files."""

    def __init__(self, *words):
        self.process = subprocess.Popen(
            ["unshare", "--mount", "sh", "-c", test_killed.ALONE, HOME, sys.executable, "-B", __file__,
             *map(str, words)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def ready(self):
        if self.process.stdout.readline() != "ready\n":
            raise AssertionError(self.process.communicate()[1])

    def go(self):
        out, error = self.process.communicate("go\n")
        if self.process.returncode:
            raise AssertionError(error)
        return json.loads(out)


@linux.only
class Updated(unittest.TestCase):
    def setUp(self):
        install("old", *FILES)

    def updated(self, *which):
        """Starts nginx and its customers, and then updates these packages."""
        server = Nginx()
        self.addCleanup(server.close)
        self.at, load = ("127.0.0.1", server.port), Load(server)
        install("new", *which)
        for pid in [server.pid, *server.workers()]:
            self.assertEqual(deleted(pid), sorted(file for name in which for file in FILES[name]))
        return server, load

    def ok(self, server, command, state):
        code, reply = server.shield(command)
        self.assertEqual((code, reply.get("state")), (0, state), reply)
        return reply

    def unharmed(self, load):
        """No customer saw an error, and every old connection was in use."""
        got = load.stop()
        self.assertEqual(got["error_count"], 0, got["errors"])
        self.assertGreater(got["old_answers_min"], 10)

    def test_every_command_and_new_workers(self):
        for which in (["libc"], ["openssl"], ["libc", "openssl"]):
            with self.subTest(which):
                install("old", *FILES)
                server, load = self.updated(*which)
                before = accepted(self.at)
                self.assertEqual(self.ok(server, "status", "old")["openssl"], "3.0.13")
                self.ok(server, "apply", "new")
                self.assertEqual(accepted(self.at), [NEW] + before)
                self.ok(server, "undo", "old")
                self.assertEqual(accepted(self.at), before)
                self.ok(server, "apply", "new")
                self.unharmed(load)
                self.new_workers(server)

    def new_workers(self, server):
        """After a reload and after a crash they come from the main process."""
        before = server.workers()
        server.signal("HUP")
        wait_for(lambda: len(server.workers()) == 2 and not set(before) & set(server.workers()))
        self.ok(server, "status", "new")
        dead = server.workers()[0]
        os.kill(dead, 9)
        wait_for(lambda: len(server.workers()) == 2 and dead not in server.workers())
        self.ok(server, "status", "new")
        self.assertEqual(server.log().count("exited on signal"), 1, server.log())

    def test_the_rehearsal(self):
        server, load = self.updated(*FILES)
        groups = [NEW] + accepted(self.at)
        done = subprocess.run([sys.executable, SHIELD / "trial.py", str(server.pid), ":".join(groups)],
                              capture_output=True, text=True, check=True)
        facts = json.loads(done.stdout)
        self.assertEqual(judge.problems(facts, {"target": {"version": "3.0.13"}}), [], facts)
        self.unharmed(load)

    def test_a_libc_that_was_changed_in_memory(self):
        """Planted: then the file does not say what is in the process."""
        server, load = self.updated(*FILES)
        row = re.search(r"^((\w+)-\w+) .*/libc\.so\.6 \(deleted\)$",
                        Path(f"/proc/{server.pid}/maps").read_text(), re.M)
        code = Elf(Path(f"/proc/{server.pid}/map_files/{row[1]}").read_bytes()).code()
        end = int(row[2], 16) + code[4] + code[7]
        for place, reason in ((end - 1, "its libc in memory is not as in the file"),
                              (end, "the room in its libc is in use")):
            with self.subTest(reason), open(f"/proc/{server.pid}/mem", "r+b", 0) as memory:
                memory.seek(place)
                was = memory.read(1)
                memory.seek(place)
                memory.write(bytes([was[0] ^ 1]))
                code, reply = server.shield("apply")
                memory.seek(place)
                memory.write(was)
                self.assertEqual(code, 1, reply)
                self.assertIn(reason, reply["error"])
                self.assertEqual({chosen(self.at) for _ in range(8)}, {"X25519"})
        self.assertFalse(list(HOME.glob(f"{server.pid}-*/*")))
        self.ok(server, "apply", "new")
        self.unharmed(load)

    def test_killed_at_each_step(self):
        """One nginx for each step, all started before the update. The steps must
        be those of an upgrade without an update, or a future gives no verdict."""
        file = Path(self.enterContext(test_killed.tempfile.TemporaryDirectory())) / "steps"
        test_killed.apart("count", file, "")
        steps = json.loads(file.read_text())
        during = [(steps.index(f"{who} runs our call") + 1, late / 2000)
                  for who in ("master", "worker 1") for late in range(10)]
        waiting = []
        for number, late in [*((number, 0) for number in range(len(steps) + 1)), *during]:
            waiting.append(Waiting(number, file, late))
            waiting[-1].ready()
        install("new", *FILES)
        with ThreadPoolExecutor(4) as pool:
            got = list(pool.map(Waiting.go, waiting))
        print(f"\nafter an update: killed at each of {len(steps)} steps, or not at all, "
              f"and {len(during)} times while nginx runs our call")
        self.assertEqual([future for future in got if not future[0]], [])
        every = sorted(file for files in FILES.values() for file in files)
        self.assertEqual([future for future in got if future[2] != every], [])


if __name__ == "__main__":
    one(*sys.argv[1:])
