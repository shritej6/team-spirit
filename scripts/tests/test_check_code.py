"""Every rule of scripts/check-code.py must find the fault that is planted for it."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("check_code", ROOT / "scripts/check-code.py")
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)
COMMIT, DIGEST = "3d3c42e5aac5ba805825da76410c181273ba90b1", "@sha256:" + "5b" * 32


def function(lines, name="f", indent=""):
    return f"{indent}def {name}():\n" + f"{indent}    pass\n" * (lines - 1)


class Rules(unittest.TestCase):
    def faults(self, path, text):
        return list(check.problems(path, text))

    def test_a_function_over_forty_lines(self):
        self.assertEqual(self.faults("a.py", function(40)), [])
        self.assertIn("f has 41 lines", self.faults("a.py", function(41))[0])
        self.assertIn("C.g has 41 lines", self.faults("a.py", "class C:\n" + function(41, "g", "    "))[0])

    def test_an_exception_may_not_grow(self):
        (path, name), lines = next(iter(check.LONGER.items()))
        inside, _, method = name.rpartition(".")
        head = f"class {inside}:\n" if inside else ""
        for more, count in ((0, 0), (1, 1)):
            text = head + function(lines + more, method, "    " if inside else "")
            self.assertEqual(len(self.faults(path, text)), count)

    def test_each_exception_is_still_needed(self):
        for path, name in check.LONGER:
            found = dict(check.functions(check.ast.parse((ROOT / path).read_text())))
            self.assertGreater(found[name].end_lineno - found[name].lineno + 1, check.MOST_LINES, name)
        for path, name in check.UNUSED:
            self.assertIn(name, (ROOT / path).read_text())

    def test_a_file_over_five_hundred_lines(self):
        for path in ("a.py", "a.sh", "a.md", "a.rs", "a.js"):
            self.assertEqual(self.faults(path, "\n" * 500), [])
            self.assertIn("501 lines", self.faults(path, "\n" * 501)[0])

    def test_an_import_that_is_not_used(self):
        for text in ("import json\n", "import json as j\njson = 1\n", "from a import b\n'b'\n", "def f():\n    import os.path\n"):
            self.assertIn("not used", self.faults("a.py", text)[0])
        for text in ("import os.path\nos.sep\n", "from __future__ import annotations\n", "from a import B\ndef f(x: 'B | None'): pass\n"):
            self.assertEqual(self.faults("a.py", text), [])

    def test_an_action_without_its_commit_or_version(self):
        path = ".github/workflows/a.yml"
        self.assertEqual(self.faults(path, f"      - uses: actions/checkout@{COMMIT} # v7.0.1\n        uses: ./here\n"), [])
        for uses in ("actions/checkout@v7", "actions/checkout", f"actions/checkout@{COMMIT[:12]} # v7.0.1",
                     f"actions/checkout@{COMMIT}", f"actions/checkout@{COMMIT} # newest"):
            self.assertEqual(len(self.faults(path, f"      - uses: {uses}\n")), 1, uses)

    def test_an_image_without_its_digest(self):
        for path in ("scripts/a.sh", "demo/a/Dockerfile", ".github/workflows/a.yml"):
            text = "FROM docker.io/library/busybox:1.37"
            self.assertEqual(self.faults(path, text + DIGEST + "\n"), [])
            self.assertEqual(len(self.faults(path, text + "\n")), 1)
        self.assertEqual(len(self.faults("a/Dockerfile", f"FROM busybox{DIGEST}\n")), 1)


if __name__ == "__main__":
    unittest.main()
