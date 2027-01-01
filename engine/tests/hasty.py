"""The engine, which waits a second and not minutes for what does not go away."""

import sys

from engine import __main__, cluster

cluster.REMOVING = cluster.CLEARING = 1

if __name__ == "__main__":
    sys.exit(__main__.main())
