"""An engine with a planted fault: it answers machines of a group while others are saved.

The real engine holds all answers until every machine of the group is saved. Without
that rule one machine is saved with a message that another was saved without.
The tests run this engine to show that they notice.
"""

import sys

from engine import __main__, conductor, ledger


class Nothing(set):
    """A set that stays empty."""

    def add(self, _: object) -> None:
        """Forgets which world is being saved."""


# The rule is kept in two places: on disk in the ledger, and in memory in the conductor.
ledger.Ledger.frozen_by = lambda *_: None
begin = conductor.Conductor.__post_init__


def forgetful(self: conductor.Conductor) -> None:
    """Makes a conductor that does not remember which worlds are being saved."""
    begin(self)
    self._saving = Nothing()


conductor.Conductor.__post_init__ = forgetful

if __name__ == "__main__":
    sys.exit(__main__.main())
