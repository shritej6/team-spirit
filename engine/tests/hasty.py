"""The engine, which waits a second and not minutes for a machine to be removed."""

import sys

from engine import __main__, cluster

cluster.REMOVING = 1

if __name__ == "__main__":
    sys.exit(__main__.main())
