"""Makes the lines of one measurement: one for each future, and one for the whole.
scripts/test-nginx-start.sh runs it after each measurement, and summary.py reads them.

usage: record.py WAY HOW AT_ONCE RUN FOLDER BEGAN ENDED [MACHINE]
FOLDER has `cost` (scripts/cpu-seconds.sh), `watch` (watch.py), and `futures`
(race.py); or, for copies, `copies.worlds` (the engine) and `calls` (timed-vx.sh).
"""
import hashlib
import json
import sys
from pathlib import Path


def lines_of(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def without_times(note):
    """The note and the times that timed.py put behind it."""
    text, brace, times = note.rpartition(" {")
    if not brace:
        raise ValueError(f"no times in the note {note!r}")
    return text, json.loads("{" + times)


def parse(calls):
    """Each call to `vx` that timed-vx.sh noted: times, success, id and words."""
    for line in calls.splitlines():
        began, ended, code, ident, words = line.split("\t")
        yield {"began": float(began), "ended": float(ended), "good": code == "0",
               "id": ident, "words": words.split()}


def _copy_times(calls, suffix):
    """The machine of the copy whose name ends with `suffix`, when it had started, the
    seconds of its parts so far, and when it began. The last try counts."""
    named = [one for one in calls if one["good"] and "--name" in one["words"]
             and one["words"][one["words"].index("--name") + 1].endswith(suffix)]
    disk = [one for one in named if one["words"][:2] == ["disk", "copy"]][-1]
    start = [one for one in named if one["words"][:2] == ["machine", "create"]][-1]
    return start["id"], start["ended"], {
        "copy the disk": start["began"] - disk["began"],
        "start the copy": start["ended"] - start["began"]}, disk["began"]


def _ending(calls, machine):
    """When the engine had the verdict and began to end the machine, and when it was gone."""
    about = [one for one in calls if one["words"][0] == "machine" and one["words"][2] == machine
             and one["words"][1] in ("stop", "remove")]
    return about[0]["began"], about[-1]["ended"]


def copies(worlds, calls, first):
    """A line for each future, and when the machine was saved and the last verdict came.
    `first` is the machine that was saved: it goes on itself as one of the futures."""
    calls, lines, verdicts = list(parse(calls)), [], []
    saved = [one for one in calls if one["words"][:2] in (["machine", "capture"], ["point", "wait"])]
    for world in worlds:
        if world["answer"] is None:
            continue
        number = int(world["answer"])
        if world["state"] not in ("passed", "failed"):
            lines.append({"number": number, "passed": None, "note": world["note"], "times": {}})
            continue
        note, times = without_times(world["note"])
        suffix = hashlib.sha256(f"{world['world']}#0".encode()).hexdigest()[:20]
        machine, parts, began = first, {}, saved[-1]["ended"]
        if any(word.endswith(suffix) for one in calls for word in one["words"]):
            machine, started, parts, began = _copy_times(calls, suffix)
        verdict, gone = _ending(calls, machine)
        if parts:
            parts["wake up"] = verdict - started - times["run"] - times["check"]
        parts["clean up"] = gone - verdict
        verdicts.append(verdict)
        lines.append({"number": number, "passed": world["state"] == "passed", "note": note,
                      "times": {**times, **{part: round(seconds, 4) for part, seconds in parts.items()}},
                      "began": began, "seconds": round(gone - began, 4)})
    return lines, {"save": saved[0]["began"], "saved": saved[-1]["ended"], "last_verdict": max(verdicts)}


def levels(rows, what, began, ended):
    """Before the work, the most during it, at its end, and some seconds later."""
    before = [row[what] for row in rows if row["at"] <= began]
    during = [row[what] for row in rows if began <= row["at"] <= ended]
    after = [row[what] for row in rows if row["at"] >= ended]
    return {"before": before[-1], "peak": max(during), "after": after[0], "later": after[-1]}


def spent(rows, marks):
    """Seconds of processor time of the host between each mark and the next."""
    near = [min(rows, key=lambda row: abs(row["at"] - mark))["processor"] for mark in marks]
    return [round(after - before, 1) for before, after in zip(near, near[1:])]


def differences(futures):
    """The futures that did not end the same in every way, run and setting."""
    seen = {}
    for line in futures:
        seen.setdefault((line["how"], line["number"]), []).append(line)
    return [{"how": how, "number": number, "verdicts": sorted(
                {(one["way"], one["at_once"], one["run"], str(one["passed"])) for one in lines})}
            for (how, number), lines in sorted(seen.items())
            if len({one["passed"] for one in lines}) > 1 or lines[0]["passed"] is None]


def main(way, how, at_once, run, folder, began, ended, machine=None):
    """Prints the lines. Only copies have marks: the save, its end and the last verdict."""
    folder, began, ended = Path(folder), float(began), float(ended)
    marks = {}
    if way == "copies":
        futures, marks = copies(lines_of(folder / "copies.worlds"), (folder / "calls").read_text(), machine)
    else:
        futures = lines_of(folder / "futures")
    same = {"way": way, "how": how, "at_once": int(at_once), "run": run}
    for line in futures:
        print(json.dumps({"kind": "future", **same, **line}))
    rows = lines_of(folder / "watch")
    if marks:
        marks["processor_parts"] = dict(zip(
            ("prepare", "save", "futures", "end"), spent(rows, [began, *marks.values(), ended])))
    print(json.dumps({
        "kind": "whole", **same, "futures": len(futures), **json.loads((folder / "cost").read_text()),
        "began": began, "ended": ended, **marks,
        "verdicts": {word: sum(line["passed"] is value for line in futures)
                     for word, value in (("passed", True), ("failed", False), ("unknown", None))},
        "host": {what: levels(rows, what, began, ended) for what in ("memory", "shared", "disk", "pool")}}))


if __name__ == "__main__":
    main(*sys.argv[1:])
