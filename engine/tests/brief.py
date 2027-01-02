"""The engine, which at its end waits a second and not 15 for the disks that a lost
server holds. All futures have ended by then, and no result depends on it."""

import sys

from engine import __main__, cluster

cluster.CLEARING = 1

if __name__ == "__main__":
    sys.exit(__main__.main())
