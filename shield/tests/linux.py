"""The tests that attach to a real nginx, or use tools that only Linux has."""
import sys
import unittest

only = unittest.skipUnless(sys.platform == "linux", "needs Linux: the shield works on a running nginx there, see scripts/test-shield.sh")
