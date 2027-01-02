"""A trial removes what it made, and nothing else. And borrowed code is what its commit has."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import borrowed  # noqa: E402
import place  # noqa: E402


class Cluster(place.OneServer):
    """A place whose `vx` is a dictionary. It notes what was removed."""

    def __init__(self, things):
        super().__init__(argparse.Namespace())
        self.things, self.gone, self.broken = dict(things), [], False

    def vx(self, *words, seconds=120):
        kind, call, *more = [word for word in words if word != "--json"]
        if self.broken:
            raise place.Broken("no way to the cluster")
        if call == "list":
            return json.dumps({f"{kind}s": [{"id": key[1], "name": name} for key, name in self.things.items() if key[0] == kind]})
        if call == "get":
            return json.dumps({"shape": {"devices": [{"kind": "block", "disk": f"disk-{more[0]}"}]}})
        if call in ("wait", "hibernate", "wake"):
            return ""
        if call in ("remove", "release"):
            self.gone.append((kind, more[0]))
            del self.things[kind, more[0]]
            return ""
        name = more[more.index("--name") + 1]
        self.things[kind, f"id-{name}"] = name
        return json.dumps({"id": f"id-{name}", "address": "192.0.2.1", "port": 1})

    def begin(self):
        self.book, self.base = "", "base"
        with mock.patch.object(Cluster, "ask", lambda self, *words, **_: json.loads(self.vx(*words) or "{}")):
            return self.start("r1-001", 0)[0]


class Helped(unittest.TestCase):
    def test_a_server_without_the_check_of_the_way_back_is_told(self):
        two = place.TwoServers(argparse.Namespace())
        for values, found in ((("2\n", "2\n"), False), (("2\n", "0\n"), True)):
            with mock.patch.object(place, "run", side_effect=values):
                self.assertEqual(bool(two.helped()), found)
        with mock.patch.object(place, "run", side_effect=place.Broken("no way there")), self.assertRaises(place.Broken):
            two.helped()


class Asleep(unittest.TestCase):
    def test_c_sleeps_and_b_does_not_hand_the_change_on(self):
        """The copy itself calls c, and goes on without an answer. So only Virtax can stop the change."""
        for asleep in (False, True):
            cluster, said = Cluster({}), []
            cluster.options = argparse.Namespace(all_named=False, asleep=asleep)
            made = cluster.vx
            cluster.vx = lambda *words, made=made, said=said, **more: (said.append(words), made(*words, **more))[1]
            machines = cluster.begin()
            b = next(words for words in said if words[1] == "create" and "r1-001-b" in words)
            self.assertEqual("BOOK_PEER=c:8000" in b, not asleep)
            if asleep:
                with mock.patch.object(cluster, "ask", side_effect=[
                        {"shape": {"devices": [{"kind": "block"}, {"address": "192.0.2.5"}]}}, {"phase": "hibernated"}]):
                    cluster.put_to_sleep(machines["c"])
                self.assertIn(("machine", "hibernate", machines["c"], "--wait"), said)
                self.assertIn("192.0.2.5", cluster.change)
                with mock.patch.object(cluster, "ask", side_effect=[{"phase": "hibernated"}, {"phase": "running"}]):
                    cluster.wake(machines["c"])
                    cluster.wake(machines["c"])              # it runs already
                self.assertEqual(said.count(("machine", "wake", machines["c"], "--wait")), 1)

    def test_a_machine_that_is_awake_is_no_such_trial(self):
        cluster = Cluster({})
        with mock.patch.object(cluster, "vx", return_value=""), self.assertRaises(place.Broken), \
                mock.patch.object(cluster, "ask", side_effect=[{"shape": {"devices": [{"address": "192.0.2.5"}]}}, {"phase": "running"}]):
            cluster.put_to_sleep("m")


class Build(unittest.TestCase):
    def test_the_build_that_runs_is_read(self):
        for said, build in (("The cluster runs build e6a00493cdc63c17.\nIt applies\n", "e6a00493cdc63c17"), ("no idea\n", None)):
            with mock.patch.object(place, "run", return_value=said):
                self.assertEqual(place.OneServer(argparse.Namespace()).build(), build)


class Rested(unittest.TestCase):
    """systemd waits longer after each death of a worker. A trial stands for one death."""

    def go(self, reset, counts):
        two, said = place.TwoServers(argparse.Namespace()), []

        def run(words, seconds=120):
            said.append(words[-2:])
            return f"{counts.pop(0)}\n" if "show" in words else ""
        with mock.patch.object(place, "run", side_effect=run):
            return two.rest(reset), said.count(["reset-failed", "virtax-worker"])

    def test_the_count_of_each_server_is_set_back_or_left(self):
        self.assertEqual(self.go(True, [0, 0]), (0, 2))
        self.assertEqual(self.go(False, [1, 4]), (4, 0))

    def test_a_reset_that_did_nothing_is_no_trial(self):
        with self.assertRaises(place.Broken):
            self.go(True, [0, 3])


OTHERS = {("machine", "theirs"): "theirs", ("disk", "base"): "change-base"}


class Removing(unittest.TestCase):
    def setUp(self):
        self.cluster = Cluster(OTHERS)
        self.vx = mock.patch.object(place.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "0", ""))
        self.vx.start()
        self.addCleanup(self.vx.stop)
        self.wait = mock.patch.object(Cluster, "removed", lambda self, kind, one: self.vx(kind, "remove", one))
        self.wait.start()
        self.addCleanup(self.wait.stop)

    def test_without_a_first_list_nothing_is_removed(self):
        for never_started in (True, False):
            if not never_started:
                self.cluster.begin()                  # an earlier trial must not lend its list
                self.cluster.clean()
                self.cluster.gone.clear()
                self.cluster.broken = True
                with self.assertRaises(place.Broken):
                    self.cluster.begin()
                self.cluster.broken = False
            with self.subTest(never_started=never_started):
                for call in (self.cluster.clean, lambda: self.cluster.left_over({})):
                    with self.assertRaises(place.Broken):
                        call()
                self.assertEqual(self.cluster.gone, [])

    def test_what_somebody_else_made_survives_and_is_told(self):
        machines = self.cluster.begin()
        self.cluster.things["machine", "new"] = "somebody's"
        self.cluster.things["disk", "new"] = "somebody's disk"
        self.assertEqual(self.cluster.left_over(machines)[:1], ["disk: r1-001-a"])      # not among the disks in use
        self.assertIn("machine: somebody's", self.cluster.left_over(machines))
        self.assertEqual(self.cluster.clean(), ["disk: somebody's disk", "machine: somebody's"])
        self.assertEqual(self.cluster.things, {**OTHERS, ("machine", "new"): "somebody's", ("disk", "new"): "somebody's disk"})

    def test_a_copy_that_stayed_is_told_and_removed_with_its_disk(self):
        machines = self.cluster.begin()
        self.cluster.things |= {("machine", "copy"): "", ("disk", "disk-copy"): ""}
        place.subprocess.run.return_value.stdout = json.dumps({"id": "x", "members": [{"machine": machines["a"], "copy": "copy"}]})
        self.cluster.status("x")
        place.subprocess.run.return_value.stdout = "0"
        self.assertIn("machine: no name", self.cluster.left_over(machines))
        self.assertEqual(self.cluster.clean(), [])
        self.assertEqual(self.cluster.things, OTHERS)


class Borrowed(unittest.TestCase):
    PATH = "demo/change/fake_vx.py"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "kept"
        self.folder.mkdir()
        patch = mock.patch.object(borrowed, "cache", lambda: self.folder)
        patch.start()
        self.addCleanup(patch.stop)

    @unittest.skipIf((borrowed.ROOT / PATH).exists(), "the file is in this tree now")
    def test_a_changed_file_is_not_used(self):
        kept = borrowed.part(self.PATH)
        good = kept.read_bytes()
        kept.write_text("print('something else')\n")
        self.assertEqual(borrowed.part(self.PATH).read_bytes(), good)
        kept.unlink()
        os.symlink(__file__, kept)
        self.assertEqual(borrowed.part(self.PATH).read_bytes(), good)
        self.assertFalse(borrowed.part(self.PATH).is_symlink())


class Cache(unittest.TestCase):
    def test_only_we_can_write_there(self):
        folder = borrowed.cache()
        self.assertEqual((folder.stat().st_mode & 0o777, folder.stat().st_uid), (0o700, os.getuid()))


if __name__ == "__main__":
    unittest.main()
