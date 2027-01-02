"""An engine with a planted fault: it uses a save (a point) that it must not use.

Two rules of the real engine are taken away. The name of a save has the name of
its machine in it, and a save that failed is removed. Without both, a world that
starts over finds the failed save of its earlier machine, each time.
The tests run this engine to show that they notice. Either rule alone is enough
to save such a world, and each has a test of its own.
"""

import sys

from engine import __main__, cluster

named = cluster.Cluster._name
# `capture` asks for a name as "WORLD@MACHINE". This leaves the machine out.
cluster.Cluster._name = lambda self, world: named(self, world.partition("@")[0])
cluster.LOST = "no error says this"

if __name__ == "__main__":
    sys.exit(__main__.main())
