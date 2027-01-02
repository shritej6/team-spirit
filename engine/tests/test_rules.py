"""Small rules of the engine. If one of them were broken, no other test would notice.

scripts/test-the-tests.sh makes small wrong changes in the code and checks that a test
fails. Where none did, a test was added here. So the rules have little in common.
"""

import contextlib
import fcntl
import socket
import struct
import threading
import time
import unittest
import unittest.mock
from fractions import Fraction

from engine import lock
from engine.cluster import Cluster
from engine.conductor import Refused
from engine.limits import QUESTION_BYTES
from engine.records import Split, Unusable
from engine.register import ONE, Register
from engine.server import receive
from engine.tests.alone import HALF, Alone, on

PASS = {"kind": "verdict", "result": "pass"}
ONCE = {"kind": "send", "to": 0, "text": "once"}


class Rules(Alone):
    def test_y_turns_the_phase_as_y_does(self) -> None:
        """H, Y and H turn 0 into a certain 1. With X in the place of Y the result is 0."""
        steps = [["reset", 0, 1], *(["gate", 0, name, 0] for name in "HYH")]
        self.assertEqual(Register(steps).chance(0), ONE)

    def test_a_question_of_exactly_1_mib_is_read_as_the_interface_says(self) -> None:
        """The longest message that docs/INTERFACES.md allows, and one byte more."""
        text = b'{"x": "' + b"y" * (1024 * 1024 - 9) + b'"}'
        for more, refused in ((b"", False), (b" ", True)):
            here, there = socket.socketpair()
            self.addCleanup(here.close)
            sender = threading.Thread(target=self.sent, args=(there, struct.pack("<I", len(text + more)) + text + more))
            sender.start()
            if refused:
                with self.assertRaisesRegex(ValueError, "too long"):
                    receive(here)
            else:
                self.assertEqual(len(receive(here)["x"]), 1024 * 1024 - 9)
            here.close()
            sender.join(30)

    @staticmethod
    def sent(stream: socket.socket, data: bytes) -> None:
        """Sends from a thread of its own, because a socket does not hold 1 MiB for a reader."""
        with stream, contextlib.suppress(OSError):       # nobody reads what is refused
            stream.sendall(data)

    def test_a_question_that_is_too_long_is_refused_before_it_is_read(self) -> None:
        here, there = socket.socketpair()
        self.addCleanup(here.close)
        there.sendall(struct.pack("<I", QUESTION_BYTES + 1))
        there.close()
        with self.assertRaisesRegex(ValueError, "too long"):
            receive(here)

    def test_a_removed_machine_takes_its_disks_with_it(self) -> None:
        cluster, asked, there = Cluster("x"), [], [{"m0"}, set()]
        cluster.machines = lambda: there.pop(0)
        cluster._once = lambda *words, **_: asked.append(words) or {"shape": {"devices": []}}
        cluster.remove("m0")
        self.assertIn(("machine", "remove", "m0", "--disks", "all"), asked)

    def test_the_likeliest_world_runs_first(self) -> None:
        ledger = self.conductor().ledger
        children = [(str(part), Fraction(part, 10)) for part in (1, 2, 4, 3)]
        ledger.split(ledger.world("root"), Split("root", 0, {"kind": "draw"}, ("point",), 4, True), children)
        order = []
        while world := ledger.likeliest(begun=False):
            order.append(world.answer)
            ledger.starting(world)
        self.assertEqual(order, ["4", "3", "2"])  # the first machine goes on as 1

    def test_a_measurement_at_no_chance_is_refused(self) -> None:
        for one in (0, 2, 3, -1):
            with self.subTest(one), self.assertRaises(Refused):
                self.conductor()._outcomes({"kind": "measure", "one": one, "of": 2})

    def test_a_verdict_that_is_neither_pass_nor_fail_is_refused(self) -> None:
        one = self.conductor()
        with self.assertRaises(Refused):
            one.answer("m0", 0, {"kind": "verdict", "result": "perhaps"})
        self.assertEqual(one.ledger.totals().unknown, 1)

    def test_what_fails_halfway_leaves_nothing_and_the_ledger_goes_on(self) -> None:
        ledger = self.conductor().ledger
        with self.assertRaises(KeyError), ledger._whole():
            ledger.postpone(ledger.world("root"), "halfway")
            raise KeyError
        self.assertEqual(ledger.world("root").state, "running")
        ledger.again(ledger.world("root"), "over", 0)      # it writes again
        self.assertEqual(ledger.world("root").state, "silent")

    def test_a_power_cut_loses_no_answer_that_was_given(self) -> None:
        ledger = self.conductor().ledger
        self.assertEqual(ledger._db.execute("PRAGMA synchronous").fetchone(), (2,))  # FULL

    def test_a_machine_that_asks_after_its_verdict_is_told_so_and_does_not_wait(self) -> None:
        one, said = self.conductor(), []
        one.answer("m0", 0, PASS)

        def ask() -> None:
            try:
                one.answer("m0", 1, HALF)
            except Refused as refused:
                said.append(str(refused))

        asks = threading.Thread(target=ask, daemon=True)
        asks.start()
        asks.join(30)  # as long only if it waits for ever
        self.assertEqual(said, ["this world has had its verdict"])
        self.assertEqual(one.ledger.totals().passed, 1)

    def test_a_failed_machine_is_kept_only_when_its_world_does_not_run_again(self) -> None:
        for repeat, kept in ((0, ["m0"]), (1, [])):
            with self.subTest(repeat=repeat):
                self.path = self.path.with_name(f"repeat-{repeat}.db")
                one, found = self.conductor(keep=1, repeat=repeat), []
                one.virtax.keep = found.append
                one.answer("m0", 0, HALF)
                one.answer("m0", 1, {"kind": "verdict", "result": "fail"})
                one._pool.shutdown(wait=True)
                self.assertEqual((found, one.virtax.removed), (kept, [] if kept else ["m0"]))

    def test_no_copy_starts_once_the_time_is_used_up(self) -> None:
        one = self.conductor(seconds=100)
        one.answer("m0", 0, HALF)
        now = time.monotonic()
        for after, begins in ((101, False), (99, True)):
            one._began = now - after
            self.assertEqual(one._begin_next(), begins, f"after {after} s of 100")
        one._pool.shutdown(wait=True)  # the copy has begun

    def test_two_long_questions_that_begin_alike_are_not_the_same(self) -> None:
        one, first = self.conductor(), ONCE | {"text": "x" * 1000 + "a"}
        for _ in range(2):  # the device asks again
            self.assertEqual(one.answer("m0", 0, first), "")
        with self.assertRaisesRegex(Refused, "restarted"):
            one.answer("m0", 0, ONCE | {"text": "x" * 1000 + "b"})

    def test_a_gate_on_one_qubit_twice_is_refused(self) -> None:
        one = self.conductor()
        one.answer("m0", 0, on("reset", 2))
        self.assertEqual(one.answer("m0", 1, on("gate", "CX", 0, 1)), "")
        with self.assertRaisesRegex(Refused, "two different qubits"):
            one.answer("m0", 2, on("gate", "CX", 1, 1))

    def test_a_lock_on_a_file_that_was_removed_holds_nothing(self) -> None:
        """This engine opens the lock file. Only then does the engine before it remove that file,
        and a third engine locks a new one. This one must not go on beside the third. `late`
        makes these events happen just before the first lock."""
        path, third, real = self.path.with_name("run.db.lock"), [], fcntl.flock

        def late(file: int, how: int) -> None:
            if not third:
                path.unlink()
                third.append(path.open("w"))
                self.addCleanup(third[0].close)
                real(third[0], how)
            real(file, how)

        with (unittest.mock.patch.object(lock, "WAITING", 0.2), unittest.mock.patch.object(fcntl, "flock", late),
              self.assertRaisesRegex(Unusable, "another engine"), lock.alone(self.path)):
            self.fail("two engines hold one ledger")
        third[0].close()
        with lock.alone(self.path):  # nobody has it any more
            self.assertTrue(path.exists())


class Group(Alone):
    def split_and_start(self) -> tuple:
        """m1 has sent a message, and is saved before it hears that this was done. The random
        question of m0 makes the save. Returns the engine and the two machines of the copy."""
        one = self.conductor("m0", "m1")
        self.assertEqual(one.answer("m1", 0, ONCE), "")
        one.answer("m0", 0, HALF)
        return one, *self.start(one, "root:1")

    def test_a_copy_that_sends_again_what_was_sent_doubles_no_message(self) -> None:
        one, first, second = self.split_and_start()
        self.assertEqual(one.answer(second, 0, ONCE), "")
        self.assertEqual(one.ledger.waiting_messages(one.ledger.world("root:1")), (1, 4))
        self.assertEqual(one.answer(first, 1, {"kind": "receive"}), "once")

    def test_a_group_that_lost_one_machine_starts_over_at_once(self) -> None:
        one, first, _ = self.split_and_start()
        one.virtax.machines = lambda: {first, "m0", "m1"}
        one._take_up()
        self.assertEqual(one.ledger.world("root:1").state, "planned")


if __name__ == "__main__":
    unittest.main()
