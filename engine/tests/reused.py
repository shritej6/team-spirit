"""The engine without its two rules on saves that must not be used: a save is
named after its machine too, and one that failed is removed.

A world that starts over then finds the failed save of its earlier machine,
each time. The tests run it to show that they notice. Either rule is enough to
save such a world; each has a test of its own.
"""

import sys

from engine import __main__, cluster

named = cluster.Cluster._name
cluster.Cluster._name = lambda self, world: named(self, world.partition("@")[0])
cluster.LOST = "no error says this"

if __name__ == "__main__":
    sys.exit(__main__.main())
