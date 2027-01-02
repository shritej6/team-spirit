"""What after.py finds in a machine that was started from its disk alone. nginx, the
shield and the disk are made here. Run: python3 -m unittest discover -s demo/power/tests"""
import contextlib
import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import after  # noqa: E402

mission = after.mission
ADDRESS = ("127.0.0.1", 443)


class Server:
    """Stands in for nginx as the shield sees it."""

    def __init__(self, base=None, processes=(7, 8), listens=(ADDRESS,)):
        self.master, self.base, self.there, self.listens = 7, base, processes, listens

    def processes(self):
        return list(self.there)

    def listening(self):
        return list(self.listens)


class Disk(unittest.TestCase):
    """A folder in the place of the machine's disk, and a clock that goes on only in a sleep."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.clock = [0.0]

        def sleep(seconds):
            self.clock[0] += seconds
        self.replace(after, time=SimpleNamespace(monotonic=lambda: self.clock[0], sleep=sleep), HOME=self.folder / "home")
        self.replace(after.inside, PID_FILE=self.folder / "pid", LOOSE=self.folder / "loose", NOTES=self.folder / "notes",
                     boot_id=lambda: "a boot", uptime=lambda: 3.5)
        for name in ("home/7-9", "notes", "shield/build"):
            (self.folder / name).mkdir(parents=True)

    def replace(self, where, **names):
        patch = mock.patch.multiple(where, **names)
        patch.start()
        self.addCleanup(patch.stop)


class Found(Disk):
    def test_how_much_of_a_file_is_there(self):
        for words, said in ((b"abcd", "whole"), (b"", "empty"), (b"\0\0", "zeros"), (b"ab", "short"), (b"ax", "wrong bytes"),
                            (b"abcde", "wrong bytes"), (b"a\0", "wrong bytes")):
            self.assertEqual(after.compared(words, b"abcd"), said, words)

    def test_the_file_that_was_never_synced(self):
        self.assertEqual(after.loose(), "absent")
        for words, said in (("", "empty"), (after.inside.LOOSE_TEXT, "whole")):
            after.inside.LOOSE.write_text(words)
            self.assertEqual(after.loose(), said)

    def test_what_the_change_left_in_its_folder(self):
        self.replace(mission, SHIELD=self.folder / "shield")
        (self.folder / "shield/build/agent.so").write_bytes(b"agent")
        base = self.folder / "home/7-9"
        for name, words in (("agent.so", b"age"), ("x/control", struct.pack("II", 5, 1) + bytes(248)), ("y/control", b""),
                            ("z/control", struct.pack("II", 1, 0)), ("note", b"n")):
            (base / name).parent.mkdir(exist_ok=True)
            (base / name).write_bytes(words)
        found = {one["file"]: {key: one[key] for key in ("is", "says_upgraded") if key in one} for one in after.left_over(None)}
        self.assertEqual({name: one for name, one in found.items() if one},
                         {"agent.so": {"is": "short"}, "x/control": {"is": "whole", "says_upgraded": True},
                          "y/control": {"is": "empty", "says_upgraded": False}, "z/control": {"is": "short", "says_upgraded": False}})
        self.assertIn("note", found)
        for server, its_own in ((None, False), (Server(base), True), (Server(self.folder), False)):
            self.assertEqual({one["has_name_of_this_nginx"] for one in after.left_over(server)}, {its_own})

    def test_only_what_the_kernel_said_of_the_file_system(self):
        said = SimpleNamespace(stdout="[ 0.1] EXT4-fs (vda): recovery complete\n[ 0.2] something else\n")
        with mock.patch.object(after.subprocess, "run", return_value=said):
            self.assertEqual(after.journal(), ["EXT4-fs (vda): recovery complete"])


class Nginx(Disk):
    def test_it_has_started_once_it_has_a_worker_and_listens(self):
        ready = Server()
        looks = [OSError(), mission.Refused("not nginx"), Server(processes=(7,)), Server(listens=()), ready]

        def look(number):
            self.assertEqual(number, 7)
            found = looks.pop(0)
            if isinstance(found, Exception):
                raise found
            return found
        self.replace(mission, Server=look)
        after.inside.PID_FILE.write_text("7\n")
        self.assertIs(after.nginx_by_itself(), ready)
        self.assertEqual(looks, [])

    def test_one_that_never_starts_is_waited_for_and_then_it_is_none(self):
        self.assertIsNone(after.nginx_by_itself())
        self.assertAlmostEqual(self.clock[0], after.WAIT, delta=0.2)

    def test_what_it_says_and_what_customers_get_are_told_apart(self):
        groups = iter(["new", "old"] * 4)
        self.replace(mission, chosen=lambda _: next(groups))
        self.replace(mission.shield, status=lambda _: {"state": "new"})
        self.assertEqual(after.claims(Server(), ADDRESS), {"key_exchange": ["new", "old"], "shield_says": "new"})

        def refused(_):
            raise mission.Refused("no nginx")
        self.replace(mission.shield, status=refused)
        self.assertEqual(after.claims(Server(), ADDRESS), {"key_exchange": [], "shield_says": "no answer: no nginx"})


class Again(Disk):
    """The upgrade runs once more after the start."""

    def again(self, how, undone=(), wrong=(), main=(), before=None):
        self.ran = []
        customers = mock.Mock(main_process=lambda: list(main), ask_before=mock.Mock(side_effect=before))
        self.replace(after.inside, undo=lambda master: self.ran.append(("undo", master)) or list(undone))
        self.replace(mission, Customers=lambda _: customers, again=lambda _, master, how: self.ran.append((how, master)) or list(wrong))
        return after.again(Server(), how)

    def test_each_kind_of_change_is_repaired_by_the_right_one(self):
        for how, ran in (("now", [("now", 7)]), ("before", [("before", 7)]), ("cut", [("cut", 7)]), ("torn", [("cut", 7)]),
                         ("undo", [("undo", 7), ("cut", 7)])):
            self.assertEqual((self.again(how), self.ran), ([], ran), how)

    def test_everything_that_goes_wrong_is_told(self):
        self.assertEqual(self.again("undo", ["no undo"], ["no upgrade"], ["dead"]), ["no undo", "no upgrade", "dead"])
        for error in (SystemExit("no answer"), mission.NoAnswer("no answer"), OSError("no answer")):
            self.assertEqual(self.again("now", before=error), ["after the start: no answer"])


class Facts(Disk):
    def facts(self, server):
        (after.inside.NOTES / "nginx").write_text("x" * 500 + "said")
        (after.inside.NOTES / "held").write_text("1")
        self.replace(after, nginx_by_itself=lambda: server, journal=lambda: [], claims=lambda *_: {"shield_says": "new"},
                     again=lambda *_: ["wrong"])
        asked = []
        self.replace(mission, ask_new=lambda *words: asked.append(words) or "good")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            after.main("now")
        return json.loads(said.getvalue()), asked

    def test_without_nginx_nobody_is_asked(self):
        facts, asked = self.facts(None)
        self.assertEqual((facts["nginx_runs"], asked), (False, []))
        self.assertEqual((facts["boot"], facts["uptime"], facts["memory_notes"]), ("a boot", 3.5, ["held"]))
        self.assertEqual((len(facts["nginx_said"]), facts["nginx_said"][-4:]), (400, "said"))
        self.assertNotIn("again", facts)

    def test_with_nginx_a_new_customer_asks_for_the_page_of_the_setup(self):
        facts, asked = self.facts(Server())
        self.assertEqual(asked, [(ADDRESS, after.page_expected())])
        self.assertEqual((facts["nginx_runs"], facts["page"], facts["again"], facts["shield_says"]), (True, "good", ["wrong"], "new"))


if __name__ == "__main__":
    unittest.main()
