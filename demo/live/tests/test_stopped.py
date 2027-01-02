"""What is kept when a machine of the live test stops by itself.
Run: python3 -m unittest discover -s demo/live/tests"""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lab  # noqa: E402
import live  # noqa: E402

THERE = {"mch_outside": {"phase": "stopped", "wanted": "running", "ended": {"signal": "KILL"}, "name": "ours"},
         "mch_live": {"phase": "running", "wanted": "running"}}


class Stopped(unittest.TestCase):
    def setUp(self):
        self.lab = lab.Lab()
        for machine in THERE:
            self.lab._later("machine", "remove", "--disks", "all", machine)
            self.lab._later("machine", "stop", "--force", "--wait", machine)
        self.lab._later("network", "remove", "net_1")

    def kept(self, vx):
        """What why_stopped keeps, and what it prints, when `vx` answers in this way."""
        said = io.StringIO()
        with mock.patch.object(lab, "vx", vx), contextlib.redirect_stderr(said):
            return live.why_stopped(self.lab), said.getvalue()

    def test_how_its_program_ended_is_kept_and_said(self):
        kept, said = self.kept(lambda kind, verb, name, _: json.dumps(THERE[name]))
        self.assertEqual(kept, [{"phase": "stopped", "wanted": "running", "ended": {"signal": "KILL"}, "waiting": None}])
        self.assertIn("KILL", said)

    def test_no_answer_does_not_hide_the_first_error(self):
        kept, _ = self.kept(mock.Mock(side_effect=live.Refused("no such machine")))
        self.assertEqual(kept, [{"unknown": "no such machine"}])


if __name__ == "__main__":
    unittest.main()
