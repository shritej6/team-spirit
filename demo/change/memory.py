"""Did any machine come back without its memory? The judge asks this of a and b alone (its rule 7).
Here all four are asked, and the word of Virtax itself is read too.

Each machine's program has a random word, `life`, that is in its memory and never on its disk. Every
answer carries it. So a machine that started cold from its disk answers with another word.

usage: memory.py FOLDER     exit code 1: in a trial that promises "memory", a machine lost it,
                            or a machine was not heard after the end, so that nobody can say
Trials with the promise "no mix" are listed and not red: a server may be lost before the save is whole.
"""
import json
import sys
from pathlib import Path

import record


def lives(folder, name):
    """The answers of each machine: the time of each and its `life`."""
    found = {letter: [] for letter in "abcd"}
    for one in record.read(folder / f"answers-{name}.jsonl.gz"):
        if one["ok"]:
            found["a"].append((one["t1"], one["life"]))
            found["b"].append((one["t1"], one["life_b"]))
    for one in record.read(folder / f"others-{name}.jsonl.gz"):
        if one["ok"]:
            found[one["m"]].append((one["t1"], one["life"]))
    return found


def look(folder, row):
    """What is wrong with the memory in one trial: machines that lost it, and that nobody heard."""
    seen = lives(folder, row["trial"])
    end = max(row["began_ns"], row["hit_ns"] or 0, row["said_done_ns"] or 0)
    return {"cold": sorted({letter for letter, heard in seen.items() if len({life for _, life in heard}) > 1}),
            "told": row.get("memory_lost") or [],
            "not heard": sorted(letter for letter, heard in seen.items() if not any(at > end for at, _ in heard))}


def found(folder):
    """Each trial in which something is wrong, with its promise. A trial that was cut off has no answer."""
    folder = Path(folder)
    for row in record.read(folder / "trials.jsonl"):
        wrong = {"not heard": ["a", "b", "c", "d"]} if row["began_ns"] is None else \
            {what: letters for what, letters in look(folder, row).items() if letters}
        if wrong:
            yield row["trial"], row["promise"], row["state"], wrong


def main(words):
    if len(words) != 1:
        sys.exit(__doc__[__doc__.index("usage:"):].split("\n\n")[0])
    red = 0
    for name, promise, state, wrong in found(words[0]):
        red += promise == "memory"
        print(f"{'RED' if promise == 'memory' else 'COUNTED'} {name}, {state}: memory {json.dumps(wrong)}")
    if not red:
        print("each machine kept its memory where that is promised")
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
