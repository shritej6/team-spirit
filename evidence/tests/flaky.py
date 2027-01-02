"""A program under test that fails on every second run. Its argument is a file in which it counts the runs."""
import json
import sys
from pathlib import Path

count = Path(sys.argv[1])
runs = int(count.read_text() or 0) if count.exists() else 0
count.write_text(str(runs + 1))
for turn in range(2):
    print(json.dumps({"cmd": "DRAW", "model": "coin"}), flush=True)
    sys.stdin.readline()
print(json.dumps({"cmd": "VERDICT", "result": "fail" if runs % 2 else "pass", "note": ""}), flush=True)
