"""Tests scripts/count-patches.py: what counts as a test, and that a file without lines is refused."""

import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "count_patches", Path(__file__).resolve().parents[1] / "count-patches.py"
)
count_patches = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(count_patches)


class Count(unittest.TestCase):
    def test_tests_and_code_are_told_apart(self):
        for name in ("a/src/vm_tests.rs", "a/src/tests.rs", "a/tests/hosts.rs", "a/src/fabric_tests/private.rs", "a/rig.rs"):
            self.assertTrue(count_patches.is_test(name), name)
        for name in ("a/src/vm.rs", "a/src/attests/vm.rs", "a/proto/change.proto", "tests.toml"):
            self.assertFalse(count_patches.is_test(name), name)

    def test_lines_are_added_up(self):
        said = "3\t1\ta/src/vm.rs\n4\t0\ta/src/vm_tests.rs\n2\t2\ta/src/new.rs\n"
        self.assertEqual(count_patches.count(said), {"code": 5, "tests": 4, "removed": 3})

    def test_a_file_that_is_not_text_is_refused(self):
        with self.assertRaises(SystemExit):
            count_patches.count("-\t-\ta/log.bin\n")


if __name__ == "__main__":
    unittest.main()
