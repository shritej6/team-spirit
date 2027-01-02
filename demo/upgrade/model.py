"""Prints the engine's table of futures: not killed, or killed at one of the steps
in FILE, which mission.py wrote. Every one gets the same share, so the failure rate counts
futures. It is not how likely a kill is in real life. usage: model.py FILE
"""
import json
import sys

with open(sys.argv[1], encoding="utf-8") as file:
    COUNT = len(json.load(file)) + 1
print(json.dumps({"kill": {"one_of": [f"1/{COUNT}"] * COUNT}}))
