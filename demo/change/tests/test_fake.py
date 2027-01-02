#!/usr/bin/env python3
"""Tests of `vx change` as its caller sees it. They run against the fake, and need no server.

CHANGE_VX names the real command, `vx`, to test that one on a cluster: see real.py. The classes
Contract and CallerKilled are for both. The others need faults that only the fake has.
Run: python3 -m unittest discover -s demo/change/tests
On a cluster: CHANGE_VX=vx python3 demo/change/tests/test_fake.py Contract CallerKilled
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

import real

FAKE = Path(__file__).resolve().parents[1] / "fake_vx.py"
VX = os.environ.get("CHANGE_VX", f"{sys.executable} {FAKE}").split()
REAL = "CHANGE_VX" in os.environ
ADD = ["sh", "-c", "echo new >> version"]  # the change of a machine, in these tests


class Calls(real.Cluster if REAL else unittest.TestCase):
    """Two machines on two servers, each with the file `version`."""

    def setUp(self):
        if REAL:
            self.env = dict(os.environ)
            self.boot("a", "b")
            return
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.env = os.environ | {"FAKE_CHANGE": folder.name, "FAKE_WAIT": "0.1"}
        self.vx("machine", "boot", "a", "--on", "worker-0")
        self.vx("machine", "boot", "b", "--on", "worker-1")
        for name in "ab":
            self.vx("machine", "exec", name, "--", "sh", "-c", "echo old > version")

    def vx(self, *words, ends=0, **planted):
        """Makes a call that must end with this code. Returns its answer, or what it refused."""
        code, answer = self.call(*words, **planted)
        self.assertEqual(code, ends, f"{words}: {answer}")
        return answer

    def call(self, *words, **planted):
        """Makes a call. Returns its code, and its answer or what it refused."""
        words = real.said(words) if REAL else words
        done = subprocess.run([*VX, *words], env=self.env | planted, capture_output=True, text=True, check=False,
                              stdin=subprocess.DEVNULL)
        text = done.stdout or done.stderr
        text = real.answer(text) if REAL and words[1] != "exec" else text
        found = json.loads(text) if text.startswith("{") else text
        if REAL and words[1] == "begin" and "id" in found:
            self.changes.add(found["id"])
        return done.returncode, found

    def begin(self, *more, **planted):
        """An open change of a and b whose copies are changed. Returns its id."""
        change = self.vx("change", "begin", "a", "b", "--json", *more, **planted)["id"]
        for name in "ab":
            self.vx("change", "exec", change, name, "--", *ADD)
        return change

    def status(self, change, ends):
        return self.vx("change", "status", change, "--json", ends=ends)

    def versions(self):
        """The last line of `version` in each machine, as its clients see it."""
        return [self.vx("machine", "exec", name, "--", "tail", "-n1", "version").strip() for name in "ab"]

    def entries(self, *kinds):
        """The names of the entries in the log, or the entries of these kinds."""
        log = self.vx("log")["log"]
        return [entry for entry in log if entry["entry"] in kinds] if kinds else [entry["entry"] for entry in log]


class Contract(Calls):
    """What a caller may rely on, without any fault."""

    def test_commit_changes_all(self):
        change = self.begin()
        self.assertEqual(self.status(change, 2)["state"], "open")
        answer = self.vx("change", "commit", change, "--json")
        self.assertEqual((answer["state"], answer["waitingFor"]), ("done", []))
        self.assertEqual(self.versions(), ["new", "new"])
        self.assertEqual(self.status(change, 0)["state"], "done")

    def test_abort_changes_none(self):
        change = self.begin()
        self.assertEqual(self.vx("change", "abort", change)["state"], "aborted")
        self.assertEqual(self.versions(), ["old", "old"])
        self.status(change, 1)
        self.vx("change", "commit", change, ends=1)
        self.vx("change", "abort", change)

    def test_a_decided_change_cannot_be_cancelled(self):
        change = self.begin()
        self.vx("change", "commit", change)
        self.assertEqual(self.vx("change", "abort", change, ends=4)["failure"], "conflict")
        self.vx("change", "commit", change)
        self.assertEqual(self.versions(), ["new", "new"])

    def test_the_same_key_finds_the_same_change(self):
        key = uuid.uuid4().hex
        change = self.begin("--key", key)
        again = self.vx("change", "begin", "b", "a", "--key", key, "--json")
        self.assertEqual(again["id"], change)

    def test_exec_ends_as_its_command_and_only_while_open(self):
        change = self.begin()
        self.vx("change", "exec", change, "a", "--", "sh", "-c", "exit 9", ends=9)
        self.vx("change", "commit", change)
        self.vx("change", "exec", change, "a", "--", "true", ends=125)

    def test_wrong_calls_are_refused_and_hold_nothing(self):
        self.vx("change", "begin", "a", "nobody", ends=3)
        self.vx("change", "begin", "a", "a", ends=2)
        self.vx("change", "begin", ends=2)
        self.vx("change", "begin", "a", "b", "--most", "1", ends=5)
        for wrong in (["--most", "9"], ["--most", "0"], ["--limit", "soon"]):
            self.vx("change", "begin", "a", *wrong, ends=2)
        for word in ("commit", "abort", "status"):
            self.vx("change", word, "nothing", ends=3)
        self.assertEqual(self.versions(), ["old", "old"])
        self.begin()
        self.assertEqual(self.vx("change", "begin", "a", ends=4)["failure"], "conflict")

    def test_the_answer_has_the_agreed_fields(self):
        answer = self.vx("change", "begin", "a", "b", "--json")
        self.assertEqual(set(answer), {"id", "state", "ended", "key", "ripple", "membership", "waitingFor",
                                       "members"})
        # A held machine is on no server: then `on` is left out.
        self.assertEqual(set(answer["members"][0]) | {"on"},
                         {"machine", "name", "copy", "on", "state", "memoryKept"})


class CallerKilled(Calls):
    """The caller is killed in each of its calls, after a while, each time with new machines.
    `status` must tell the truth then, and the same call made again must end the change."""

    def after(self, make, words):
        """Kills the call `words(change)` after each of these times. Yields the time and the change.
        Says how many kills hit a call that still ran: a later one shows nothing."""
        hit, waits = [], (0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 1)
        for wait in waits:
            self.doCleanups()
            self.setUp()
            change = make()
            process = subprocess.Popen([*VX, *words(change)], env=self.env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(wait)
            process.kill()
            if process.wait() == -signal.SIGKILL:
                hit.append(wait)
            yield wait, change
        print(f"{words(change)[1]}: {len(hit)} of {len(waits)} kills hit it while it ran, after {hit} s", file=sys.stderr)
        self.assertTrue(hit, "no kill came while the call ran")

    def truth(self, change):
        """The state that `status` gives, which must fit its code and the machines."""
        code, answer = self.call("change", "status", change, "--json")
        state = answer["state"]
        self.assertEqual(code, {"done": 0, "aborted": 1}.get(state, 2), answer)
        if answer["ended"]:
            self.assertEqual(self.versions(), ["new", "new"] if state == "done" else ["old", "old"])
        return state

    def test_begin(self):
        def words(key):
            return ["change", "begin", "a", "b", "--key", key, "--json"]
        for wait, key in self.after(lambda: uuid.uuid4().hex, words):
            with self.subTest(wait=wait):
                change = self.vx(*words(key))["id"]
                self.assertEqual(self.truth(change), "open")
                self.vx("change", "abort", change)
                self.assertEqual(self.truth(change), "aborted")

    def test_exec(self):
        slow = ["sh", "-c", "sleep 0.5; echo new >> version"]
        for wait, change in self.after(self.begin, lambda change: ["change", "exec", change, "a", "--", *slow]):
            with self.subTest(wait=wait):
                self.assertEqual(self.truth(change), "open")
                self.vx("change", "abort", change)
                self.assertEqual(self.truth(change), "aborted")

    def test_commit(self):
        for wait, change in self.after(self.begin, lambda change: ["change", "commit", change]):
            with self.subTest(wait=wait):
                self.assertIn(self.truth(change), ("open", "closing", "committed", "done"))
                self.vx("change", "commit", change)
                self.assertEqual(self.truth(change), "done")

    def test_abort(self):
        for wait, change in self.after(self.begin, lambda change: ["change", "abort", change]):
            with self.subTest(wait=wait):
                self.assertIn(self.truth(change), ("open", "aborted"))
                self.vx("change", "abort", change)
                self.assertEqual(self.truth(change), "aborted")


class CallerDies(Calls):
    """The caller is killed before its first entry, and after each one."""

    def killed_at_each_step(self, make, words):
        """Kills the call `words(change)` at each step, each time in a new cluster. Yields
        the step and the change, until the call ends before its step comes."""
        for step in range(30):
            self.setUp()
            change = make()
            done = subprocess.run([*VX, *words(change)], env=self.env | {"FAKE_DIES": str(step)},
                                  capture_output=True, text=True, check=False)
            if done.returncode != -signal.SIGKILL:
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertGreater(step, 2, "the call was hardly killed")
                return
            self.assertEqual(done.stdout, "")
            yield step, change
        self.fail("the call never ended")

    def test_begin(self):
        words = ["change", "begin", "a", "b", "--key", "k", "--json"]
        for step, _ in self.killed_at_each_step(lambda: None, lambda _: words):
            with self.subTest(step=step):
                self.assertEqual(self.vx(*words)["state"], "open")
                self.assertEqual(self.entries().count("BeginChange"), 1)

    def test_commit(self):
        for step, change in self.killed_at_each_step(self.begin, lambda change: ["change", "commit", change]):
            with self.subTest(step=step):
                answer = self.status(change, 0 if step else 2)
                self.assertEqual(answer["state"], "done" if step else "open")
                self.vx("change", "commit", change)
                self.assertEqual(self.versions(), ["new", "new"])
                self.assertEqual(self.entries().count("CommitChange"), 1)

    def test_abort(self):
        for step, change in self.killed_at_each_step(self.begin, lambda change: ["change", "abort", change]):
            with self.subTest(step=step):
                self.assertEqual(self.status(change, 1 if step else 2)["state"], "aborted" if step else "open")
                self.vx("change", "abort", change)
                self.assertEqual(self.versions(), ["old", "old"])


class ServerDies(Calls):
    """A server is silent from one step on."""

    def test_commit_at_each_step(self):
        for step in range(1, 7):  # CommitChange, 2 x Saved, 2 x OpenMember, EndChange
            with self.subTest(step=step):
                self.setUp()
                change = self.begin(FAKE_LIMIT_MS="1500")
                done = step == 6
                answer = self.vx("change", "commit", change, ends=0 if done else 2, FAKE_LOSES=f"{step} worker-1")
                self.assertEqual(answer["waitingFor"], [] if done else ["worker-1"])
                if step < 3:  # not all saves are whole: nothing is decided yet, and time runs out
                    self.assertEqual(answer["state"], "closing")
                    self.env["FAKE_WAIT"] = "3"
                    self.assertEqual(self.vx("change", "commit", change, ends=1)["state"], "aborted")
                    self.assertEqual(self.versions(), ["old", "old"])
                    continue
                self.assertEqual(answer["state"], "done" if done else "committed")
                self.vx("server", "back", "worker-1")
                self.assertEqual(self.status(change, 0)["state"], "done")
                self.assertEqual(self.versions(), ["new", "new"])

    def test_another_server_takes_over_a_member_without_a_ticket(self):
        change = self.begin()
        answer = self.vx("change", "commit", change, ends=2, FAKE_LOSES="3 worker-1")
        self.assertEqual([one["on"] for one in answer["members"]], ["worker-0", "worker-0"])
        self.assertTrue(all(one["memoryKept"] for one in answer["members"]))
        self.assertEqual(self.versions(), ["new", "new"])
        self.assertEqual(len(self.entries("OpenMember")), 2)

    def test_a_member_with_a_ticket_is_not_started_twice(self):
        change = self.begin()
        self.vx("change", "commit", change, ends=2, FAKE_LOSES="5 worker-1")
        self.assertEqual(self.entries("TakeOver"), [])

    def test_a_machine_that_was_never_saved_loses_its_memory(self):
        answer = self.vx("change", "begin", "a", "b", ends=1, FAKE_LOSES="1 worker-1", FAKE_LIMIT_MS="100",
                         FAKE_WAIT="1")
        self.assertEqual([one["memoryKept"] for one in answer["members"]], [True, False])
        self.assertEqual(self.versions(), ["old", "old"])

    def test_all_memory_is_safe_once_begin_has_returned(self):
        change = self.begin()
        self.vx("server", "lose", "worker-1")
        answer = self.vx("change", "abort", change)
        self.assertEqual([(one["on"], one["memoryKept"]) for one in answer["members"]], [("worker-0", True)] * 2)
        self.assertEqual(self.versions(), ["old", "old"])

    def test_an_open_change_ends_when_its_time_is_over(self):
        change = self.vx("change", "begin", "a", FAKE_LIMIT_MS="500")["id"]
        time.sleep(0.5)
        self.assertEqual(self.status(change, 1)["why"], "the time limit has passed")


class Ripple(Calls):
    """A copy reaches a machine that nobody named."""

    def reach(self, change, name, ends=0):
        """The copy of a changes the machine `name`."""
        call = [sys.executable, str(FAKE), "call", name, "--", *ADD]
        return self.vx("change", "exec", change, "a", "--", *call, ends=ends)

    def test_it_joins_and_others_are_left_alone(self):
        self.vx("machine", "boot", "d")
        change = self.vx("change", "begin", "a", "--ripple")["id"]
        self.reach(change, "b")
        self.reach(change, "b")
        members = self.vx("change", "commit", change)["members"]
        self.assertEqual([one["name"] for one in members], ["a", "b"])
        self.assertEqual(members[1]["askedBy"], members[0]["machine"])
        self.assertEqual(self.versions(), ["old", "new"])

    def test_without_it_a_forgotten_machine_cancels_all(self):
        change = self.vx("change", "begin", "a")["id"]
        self.reach(change, "b", ends=4)
        self.assertEqual(self.status(change, 1)["why"], "it reaches b, which is not in it")
        self.assertEqual(self.versions()[1], "old")

    def test_one_more_than_most_cancels_all(self):
        change = self.vx("change", "begin", "a", "--ripple", "--most", "1")["id"]
        self.reach(change, "b", ends=4)
        self.assertEqual(self.status(change, 1)["why"], "it reaches more than 1 machines")

    def test_the_ninth_machine_cancels_all(self):
        change = self.vx("change", "begin", "a", "--ripple")["id"]
        for number in range(7):
            self.vx("machine", "boot", f"m{number}")
            self.reach(change, f"m{number}")
        self.reach(change, "b", ends=4)
        self.assertIn("more than 8", self.status(change, 1)["why"])


class Planted(Calls):
    """The faults that the tests above, and the judge, must notice."""

    def test_early_done_is_a_success_that_is_not_true(self):
        change = self.begin()
        answer = self.vx("change", "commit", change, FAKE_LOSES="5 worker-1", FAKE_PLANT="early-done")
        self.assertEqual((answer["state"], answer["waitingFor"]), ("committed", ["worker-1"]))

    def test_one_by_one_leaves_a_mix(self):
        change = self.begin(FAKE_LIMIT_MS="1500")
        self.vx("change", "commit", change, ends=1, FAKE_LOSES="2 worker-1", FAKE_PLANT="one-by-one", FAKE_WAIT="3")
        self.assertEqual(self.versions(), ["new", "old"])


if __name__ == "__main__":
    unittest.main()
