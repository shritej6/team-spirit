"""The three programs of the group talk here without any cluster, through the requests
that they make of /dev/qpu0. Run: python3 -m unittest discover -s demo/group/tests"""
import json
import queue
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import group  # noqa: E402

LIMIT = 30                                # seconds: as long only if somebody waits for ever


class Device:
    """What qpu.py gives a program, with the numbers of docs/INTERFACES.md. What is sent
    in the message numbered `lost` never arrives."""

    def __init__(self, me, boxes, verdicts, lost):
        self.me, self.boxes, self.verdicts, self.lost = me, boxes, verdicts, lost

    def _ask(self, request, to=None, text=""):
        if request == 4:
            return [0] if text == "cut" else self.verdicts.put(("no such model", text))
        if request == 6:
            if text.startswith("message") and self.me == group.LEFT and text.split()[1] == self.lost:
                text = "nothing"
            self.boxes[to].put(text)
            return ""
        assert request == 7, request
        return self.boxes[self.me].get(timeout=LIMIT)

    def verdict(self, passed, note):
        self.verdicts.put((passed, note))


class Talk(unittest.TestCase):
    def said(self, lost=None):
        """The verdict of the group."""
        boxes, verdicts, ends = [queue.Queue(), queue.Queue(), queue.Queue()], queue.Queue(), []
        mine = threading.local()

        def program(me, role):
            mine.device = Device(me, boxes, verdicts, lost)
            group.main(role)
            ends.append(me)
        with mock.patch.dict(sys.modules, qpu=SimpleNamespace(Qpu=lambda: mine.device)), \
                mock.patch.object(group.random, "uniform", lambda *_: 0.05):
            members = [threading.Thread(target=program, args=words, daemon=True)
                       for words in enumerate(("left", "right", "coin:2"))]
            for member in members:
                member.start()
            found = verdicts.get(timeout=LIMIT)
            for member in members:
                member.join(LIMIT)
        self.assertEqual((sorted(ends), verdicts.qsize()), ([0, 1, 2], 0))    # all end, with one verdict
        return found

    def test_when_every_message_arrives_it_passes_and_nothing_is_lost(self):
        passed, note = self.said()
        found = json.loads(note.splitlines()[0])
        self.assertTrue(passed, note)
        self.assertEqual({found[kind] for kind in group.KINDS}, {0})
        self.assertGreaterEqual(found["sent"], 2 * group.WINDOW)

    def test_one_message_that_does_not_arrive_fails_it(self):
        passed, note = self.said(lost="2")
        self.assertFalse(passed)
        self.assertEqual(json.loads(note.splitlines()[0])["lost"], 1)


if __name__ == "__main__":
    unittest.main()
