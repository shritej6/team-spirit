"""The engine without its rule that nobody is answered while a group is saved.

The tests run it to show that they notice when that rule is broken.
"""

import sys

from engine import __main__, conductor, ledger


class Nothing(set):
    def add(self, _: object) -> None:
        """Forgets which world is being saved."""


ledger.Ledger.frozen_by = lambda *_: None
begin = conductor.Conductor.__post_init__


def forgetful(self: conductor.Conductor) -> None:
    begin(self)
    self._saving = Nothing()


conductor.Conductor.__post_init__ = forgetful

if __name__ == "__main__":
    sys.exit(__main__.main())
