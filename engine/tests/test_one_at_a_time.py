"""The ledger is one connection to SQLite, and one thread at a time may use it: who does holds
the engine's lock. The server hears questions before the run begins and after it has ended."""

import unittest

from engine.ledger import Ledger
from engine.tests.alone import Alone


class Watched:
    """Stands before the ledger and notes what is called without the lock."""

    def __init__(self, ledger: Ledger, held) -> None:
        self.ledger, self.held, self.without = ledger, held, set()

    def __getattr__(self, name: str):
        if not self.held():
            self.without.add(name)
        return getattr(self.ledger, name)


class OneAtATime(Alone):
    def test_a_run_uses_the_ledger_only_with_the_lock(self) -> None:
        one = self.conductor()
        one.answer("m0", 0, {"kind": "verdict", "result": "pass"})
        one.ledger = watched = Watched(one.ledger, one._changed._is_owned)
        self.assertEqual(one.explore().passed, 1)
        self.assertEqual(watched.without, set())


if __name__ == "__main__":
    unittest.main()
