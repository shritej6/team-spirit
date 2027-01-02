"""Does the example of docs/OWN_PROGRAM.md work as the page says? The test takes the
files out of the text of the page, runs them, and compares the results.
Run: python3 -m unittest discover -s demo/own/tests
usage: test_page.py write FOLDER   only writes the files into FOLDER"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAGE = (ROOT / "docs/OWN_PROGRAM.md").read_text()


def write_files(folder):
    """The files that the page tells to make."""
    files = re.findall(r"^`mine/(\S+)`[^\n]*\n```\w*\n(.*?)^```", PAGE, re.M | re.S)
    for name, text in files:
        (Path(folder) / name).write_text(text)
    return sorted(name for name, _ in files)


class Page(unittest.TestCase):
    def test_the_program_of_the_page_gives_what_the_page_says(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(write_files(folder), ["models.json", "program.sh", "save.py"])
            for words, code, key, value in ((["over"], 1, "F", "199/10000"), (["aside"], 0, "F", "0"),
                                            (["over", "--future", "root:0"], 1, "note", "the file holds ''")):
                done = subprocess.run([sys.executable, "demo/own/laptop.py", folder, *words], cwd=ROOT, text=True, capture_output=True)
                self.assertEqual((done.returncode, json.loads(done.stdout or "{}").get(key)), (code, value), done.stderr)


if __name__ == "__main__":
    if sys.argv[1:2] == ["write"]:  # the workflow makes them, to run them in Virtax machines
        write_files(sys.argv[2])
    else:
        unittest.main()
