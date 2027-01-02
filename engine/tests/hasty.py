"""The real engine, but it waits 1 s and not up to 150 s for a machine, a point or a
disk that does not go away. Used by the tests in which something can never be removed.
"""

import sys

from engine import __main__, cluster

cluster.REMOVING = cluster.CLEARING = 1

if __name__ == "__main__":
    sys.exit(__main__.main())
