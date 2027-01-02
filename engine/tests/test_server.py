"""The engine's socket: what a broken or hostile guest can send, and write into the log.

The log must stay short and must not show a forged line. Each test asks over a real
socket, and a small class stands for the engine behind it.
"""

import socket
import tempfile
import unittest
from pathlib import Path

from engine.conductor import Refused
from engine.server import Server, receive, send


class Refusing:
    """Stands for the engine's conductor: no question is right."""

    def answer(self, machine: str, seq: int, question: dict) -> str:
        raise Refused(f"no such question: {question['kind']}")


class Broken:
    """Stands for an engine with a fault of its own."""

    def answer(self, machine: str, seq: int, question: dict) -> str:
        raise ValueError("a number is too long")


class Log(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(prefix="qf")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "s"

    def ask(self, **question: object) -> dict | None:
        """The reply to one question, or none when the server hangs up without one."""
        with socket.socket(socket.AF_UNIX) as stream:
            stream.connect(str(self.path))
            send(stream, question)
            try:
                return receive(stream)
            except ConnectionError:
                return None

    def warnings(self, *questions: dict, engine: type = Refusing) -> list[str]:
        """The lines in the log after these questions. The replies are in `self.answers`."""
        with self.assertLogs("engine", "WARNING") as said, Server(self.path, engine()):
            self.answers = [self.ask(**question) for question in questions]
        return said.output

    def test_a_machine_that_asks_wrongly_all_the_time_gets_one_line(self) -> None:
        said = self.warnings(*({"machine": "a", "seq": n, "kind": "x"} for n in range(50)),
                             {"machine": "b", "seq": 0, "kind": "x"})
        self.assertEqual(len(said), 2)
        self.assertIn("a's question 0", said[0])
        self.assertIn("b's question 0", said[1])
        # Each one still hears why it was refused.
        self.assertEqual(self.answers[49], {"seq": 49, "error": "no such question: x"})

    def test_a_line_is_short_and_is_one_line(self) -> None:
        (line,) = self.warnings({"machine": "a", "seq": 0, "kind": "x\nERROR forged " + "y" * 90_000})
        self.assertLess(len(line), 400)
        self.assertNotIn("\n", line)  # so "ERROR forged" does not look like a line of ours

    def test_messages_that_are_no_question_get_one_line_too(self) -> None:
        self.assertEqual(len(self.warnings(*[{"kind": "x"}] * 20)), 1)

    def test_a_question_without_a_machine_or_a_number_never_reaches_the_engine(self) -> None:
        for question in ({"seq": 1}, {"machine": "a"}, {"machine": 1, "seq": 1}, {"machine": "a", "seq": "1"}):
            (line,) = self.warnings({**question, "kind": "draw"}, engine=Broken)      # which would fail at it
            self.assertIn("names no machine or no number", line)

    def test_a_message_that_is_no_object_is_refused_as_such(self) -> None:
        here, there = socket.socketpair()
        with here, there:
            send(there, ["draw"])
            with self.assertRaisesRegex(ValueError, "not an object"):
                receive(here)

    def test_an_error_of_the_socket_is_not_called_another_engine(self) -> None:
        with self.assertRaises(OSError):
            Server(self.path / "no such folder" / "s", Refusing())

    def test_a_fault_of_the_engine_is_not_called_a_bad_question(self) -> None:
        question = {"machine": "a", "seq": 7, "kind": "draw"}
        (line,) = self.warnings(question, question, engine=Broken)
        self.assertTrue(line.startswith("ERROR"), line)
        self.assertIn("in answer", line)  # where it failed
        self.assertIn("the engine failed at a's question 7: ValueError", line)
        self.assertEqual(self.answers, [None, None])  # no answer: the device asks again


if __name__ == "__main__":
    unittest.main()
