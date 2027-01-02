"""`only` marks the tests that attach to a real nginx, or use tools that only Linux
has. On other systems they are skipped."""
import sys
import unittest

only = unittest.skipUnless(sys.platform == "linux", "needs Linux: the shield works on a running nginx there, see scripts/test-shield.sh")
