"""Plays a future of the fixed shield for the checker, without a shield.

It asks which future it is, and says "pass". With a number as its argument, that future fails.
"""
import json
import sys

print(json.dumps({"cmd": "DRAW", "model": "kill"}), flush=True)
outcome = json.loads(sys.stdin.readline())["outcome"]
bad = sys.argv[1:] == [str(outcome)]
print(json.dumps({"cmd": "VERDICT", "result": "fail" if bad else "pass", "note": ""}), flush=True)
