"""The real engine, but at its end it waits 1 s and not 15 s for disks that a lost
server still holds. This only saves time in the tests: all futures have ended by
then, and no result depends on this wait.
"""

import sys

from engine import __main__, cluster

cluster.CLEARING = 1

if __name__ == "__main__":
    sys.exit(__main__.main())
