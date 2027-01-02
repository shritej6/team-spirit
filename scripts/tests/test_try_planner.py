"""Tests scripts/try-planner.py, which asks Claude for plans for the shield and records them.

No test needs a key or asks Claude. A function stands for the planner and answers with a
plan that the fixed rules made, sometimes with a planted fault. The script must report
each fault, and must never save or print the key. The keys here are not real.
"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# The name of the script has a hyphen, so `import` cannot load it.
SPEC = importlib.util.spec_from_file_location(
    "try_planner", Path(__file__).resolve().parents[1] / "try-planner.py")
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)
KEYS = ("sk-ant-api-planted", "sk-ant-usr-planted")


class AuthenticationError(Exception):
    """Has the name of an error of the Claude library. The script knows it by that name."""


def answer(change=lambda plan: plan):
    """A planner that gives the plan of the fixed rules after `change`, and names a model."""
    return lambda facts: (json.dumps(change(
        tool.planner.by_rules(facts["openssl"], facts["accepted"]))), "a-model")


class TryPlanner(unittest.TestCase):
    def run_quietly(self, ask):
        """Asks once for each case, and hides what the script prints."""
        with contextlib.redirect_stdout(io.StringIO()):
            return tool.run(1, ask)

    def test_good_plans(self):
        answers = self.run_quietly(answer())
        self.assertEqual([(a["by"], a["problems"]) for a in answers], [("a-model", [])] * 2)

    def test_each_planted_fault_is_reported(self):
        def drop(plan):
            return {**plan, "groups": plan["groups"][:-1]}

        def version(plan):
            return {**plan, "target": {**plan["target"], "version": "3.0.2"}}

        def add(plan):
            return {**plan, "groups": list(dict.fromkeys([*plan["groups"], "P-521"]))}
        for change, reason in [(drop, "locks out"), (version, "wrong OpenSSL"), (add, "also allows P-521"),
                               (lambda plan: {**plan, "command": "x"}, "no usable plan")]:
            with self.subTest(reason):
                last = self.run_quietly(answer(change))[-1]
                self.assertIn(reason, " ".join(last["problems"]))

    def test_a_refused_key_stops_at_once(self):
        def refused(_):
            raise AuthenticationError("401")
        with self.assertRaisesRegex(SystemExit, "refused the key"):
            self.run_quietly(refused)

    def test_the_key_is_never_saved(self):
        for key in KEYS:
            with self.subTest(key), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "out.json"
                with self.assertRaisesRegex(SystemExit, "nothing saved"):
                    tool.save(out, [{"note": f"error with {key}"}], key)
                self.assertFalse(out.exists())
                tool.save(out, self.run_quietly(answer()), key)
                self.assertNotIn(key, out.read_text())

    def test_only_a_key_is_accepted_and_it_only_goes_to_claude(self):
        for key in KEYS:
            with self.subTest(key), mock.patch.dict(
                    os.environ, {"ANTHROPIC_API_KEY": f" {key}\r\n", "ANTHROPIC_BASE_URL": "http://x"}):
                self.assertEqual(tool.key(), key)
                self.assertEqual(os.environ["ANTHROPIC_API_KEY"], key)
                self.assertNotIn("ANTHROPIC_BASE_URL", os.environ)
        for text in ("my password", "sk-ant-x", "my sk-ant-usr-planted", "sk-ant-admin-planted", "sk-ant-oat-planted"):
            with self.subTest(text), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": text}):
                with self.assertRaisesRegex(SystemExit, "Nothing was sent") as refusal:
                    tool.key()
                self.assertNotIn(text, str(refusal.exception))


if __name__ == "__main__":
    unittest.main()
