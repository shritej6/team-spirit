"""The record of the trials of `vx change`: its format, its writer and its validator.

This file says if a record is WELL FORMED. It never says if a trial was right: that is the
work of checker/whole.py, which shares no code with this. Only the judge fills `verdict`.

usage: record.py check FOLDER     exit code 0: every trial that began has one good record
       record.py close FOLDER     gives each trial that began and has no line its line
       record.py ended FOLDER     exit code 1: a change had not ended within the told time
       record.py counts FOLDER [BUILD]    exit code 0: no trial had help, and each ran on this
                                  build, so each may be counted

A FOLDER has, for each trial NAME (a word, "-" and a number, without gaps):
  plan.jsonl               {"trial","promise","at_ns"}: written and synced BEFORE the trial begins
  trials.jsonl             one line for each trial, the fields of TRIAL below
  answers-NAME.jsonl.gz    one line for each request of the client outside, ANSWER below
  steps-NAME.txt           "T change step=STEP id=NAME member=a|b|c|d [side=new|old]", as the
                           worker and control logged it, with machine ids made into letters
  others-NAME.jsonl.gz     optional. What machines c and d answered: {"m","t0","t1","ok","v","life","seq"}

Times are time.monotonic_ns(), one clock for all programs since the runner started. The time
of day can be set back during a test, and is refused here. Version 1 is old,
2 is new. No machine id, address or key is in a kept file.

TRIAL. What ran:
  format "whole 1"; trial; seed; shape "1 server"|"2 servers"|"fake"|"unknown"; asked "commit"|"abort"
  planned: the kind that the seed chose. kind: what REALLY happened, "none" when the moment
  never came. So counting `kind` never counts a kill that did not take place.
  aim: a STEP, a window (kill.py explains them), "called" (while a copy calls c, which sleeps), or null for a moment by chance
  target: the program or server that was hit
  ripple: whether the change had to find machine c by itself. false: the caller named a, b and
  c, and Ripple was off. null in the control
  limit_s: the time limit that the caller gave the change. null in the control
  build: that of the cluster when the trial began, or null
  reset: systemd's count of the worker's restarts was set back before the trial. restarts: that
  count when the trial began. systemd waits longer the higher it is. null when nobody looked
  asleep: c was hibernated before the change, and the copies called it. null in a cut off trial
  helped: what somebody did to a server so that a known fault does not show, as the trial itself
  found it there. [] nothing, null when nobody could look. Only [] is ever counted (`counts`)
  promise: as in plan.jsonl, chosen BEFORE the trial. "memory": the moment lies inside what we promise, so every
  rule is judged. "no mix": a server is lost at any moment, and then the memory and the
  connections of its machines (R5, R7) are counted and not judged
  hit_ns: when the kill had returned. step_at_hit: the last step seen by then, "before" if none
What was seen:
  began_ns: when `begin` was first called. said_done_ns: when `commit` first ended with 0
  caller_exit: of `vx change commit`, the first 0 or 1, else 2, else null (killed, not used)
  calls: each call of the callers {"who","call","t0","t1","exit"}; t1 and exit are null when killed
  state: as `vx change status` said at the end, or "unknown". "no change" in the control
  without `vx change` (stock.py)
  because: why Virtax cancelled the change, in its own words without ids and addresses, or null. A change that ran into
  its time limit is told apart by this
  ended: whether Virtax called the change ended at the last look. ends_within_s: how long the lab
  asked at most, since the begin or the kill. A change that had not ended by then is red (`ended`)
  called_off: why the worker did not hold a machine, in its own words: ["a: ...", "a copy: ..."]. null when nobody looked
  members: the machines that it listed then, as letters, "?" for a strange one, or null
  memory_lost: the members whose memory Virtax itself calls lost, or null when it did not say
  same_change: all begins with the one key gave one id (null when fewer than two answered)
  left_over: names of what stayed, or null when nobody could look
  why: text for a person. verdict: always null here
"""
import gzip
import json
import os
import re
import sys
import time
import zlib
from pathlib import Path

FORMAT = "whole 1"
STEPS = ("held", "saved", "copied", "joined", "closed", "decided", "ticket", "opened", "taken", "ended")
PROGRAMS = ("caller", "worker", "control", "ingress")
SERVERS = ("power", "cut", "freeze")
KINDS = ("none", *PROGRAMS, *SERVERS)
WINDOWS = ("window A", "window B")
PROMISES = ("memory", "no mix")
PRIVATE = re.compile(r"mch_|\d+(?:\.\d+){3}")
NAME = re.compile(r"[a-z][\w]*-\d{3,}")
STEP_LINE = re.compile(r"\d+ change step=(\w+) id=[\w-]+ member=([abcd])(?: side=(?:new|old))?")
MEMBER = {"va": "version", "vb": "version", "life": "text", "life_b": "text", "seq": "number", "seq_b": "number"}


TIME_OF_DAY = 10 ** 17      # a clock since the start of a computer needs three years for this many ns


def moment(value):
    """A time of the one clock. The time of day is far above it."""
    return number(value) and 0 <= value < TIME_OF_DAY


def number(value):
    """A whole number. True is none."""
    return type(value) is int


def text(value):
    return type(value) is str and value != ""


def or_null(check):
    return lambda value: value is None or check(value)


def calls(value):
    """The calls that the callers made, in order."""
    return type(value) is list and all(
        type(one) is dict and text(one.get("call")) and moment(one.get("t0")) and or_null(moment)(one.get("t1"))
        and number(one.get("t1")) == number(one.get("exit")) for one in value)


TRIAL = {
    "format": lambda value: value == FORMAT, "trial": lambda value: text(value) and bool(NAME.fullmatch(value)),
    "seed": or_null(number), "shape": lambda value: value in ("1 server", "2 servers", "fake", "unknown"),
    "asked": lambda value: value in ("commit", "abort"), "planned": lambda value: value in KINDS,
    "kind": lambda value: value in KINDS, "aim": or_null(lambda value: value in (*STEPS, *WINDOWS, "called", "stock: between")), "target": or_null(text),
    "ripple": or_null(lambda value: type(value) is bool),
    "limit_s": or_null(number), "ends_within_s": or_null(number), "ended": or_null(lambda value: type(value) is bool),
    "called_off": or_null(lambda value: type(value) is list and all(text(one) and not PRIVATE.search(one) for one in value)),
    "build": or_null(text), "reset": or_null(lambda value: type(value) is bool), "restarts": or_null(lambda value: number(value) and value >= 0),
    "asleep": or_null(lambda value: type(value) is bool), "because": or_null(lambda value: text(value) and not PRIVATE.search(value)),
    "helped": or_null(lambda value: type(value) is list and all(map(text, value))),
    "promise": lambda value: value in PROMISES, "hit_ns": or_null(moment), "step_at_hit": or_null(lambda value: value in ("before", *STEPS)),
    "began_ns": or_null(moment), "said_done_ns": or_null(moment),
    "caller_exit": or_null(lambda value: number(value) and value in (0, 1, 2)), "calls": calls, "state": text,
    "members": or_null(lambda value: type(value) is list and all(one in tuple("abcd?") for one in value)),
    "memory_lost": or_null(lambda value: type(value) is list and all(one in tuple("abcd?") for one in value)),
    "same_change": or_null(lambda value: type(value) is bool),
    "left_over": or_null(lambda value: type(value) is list and all(map(text, value))),
    "why": lambda value: type(value) is str, "verdict": lambda value: value is None,
}


def trial_problems(row):
    """What is not as agreed in one line of trials.jsonl."""
    found = [f"{field} is missing" for field in TRIAL if field not in row]
    found += [f"{field} is not as agreed: {row[field]!r}" for field, good in TRIAL.items()
              if field in row and not good(row[field])]
    found += [f"{field} is not a field" for field in row if field not in TRIAL]
    if not found:
        if (row["kind"] == "none") != (row["hit_ns"] is None):
            found.append("kind and hit_ns do not agree on whether something was hit")
        if (row["hit_ns"] is None) != (row["step_at_hit"] is None):
            found.append("step_at_hit belongs to hit_ns")
        if row["kind"] not in ("none", row["planned"]):
            found.append("another kind happened than the one that was planned")
    return found


def plan_problems(row, planned):
    """What does not agree with the line that was written before the trial."""
    plan = planned.get(row.get("trial"))
    if plan is None:
        return ["it has no line in plan.jsonl"]
    found = [] if plan.get("promise") == row.get("promise") else ["its promise is not the one of plan.jsonl"]
    if number(row.get("began_ns")) and not (moment(plan.get("at_ns")) and plan["at_ns"] < row["began_ns"]):
        found.append("the plan was not written before it began")
    return found


def answer_problem(line):
    """What is not as agreed in one request of the client, or None."""
    if line.get("op") not in ("add", "all") or type(line.get("ok")) is not bool:
        return "no op or ok"
    if not number(line.get("c")) or not all(moment(line.get(field)) for field in ("t0", "t1")) or line["t0"] > line["t1"]:
        return "no connection or times"
    if line["op"] == "add" and not number(line.get("n")):
        return "an add without a number"
    if not line["ok"]:
        return None if text(line.get("err")) else "no err"
    kinds = {"version": lambda value: number(value) and value in (1, 2), "text": text, "number": number}
    bad = [field for field, kind in MEMBER.items() if not kinds[kind](line.get(field))]
    if line["op"] == "all":
        bad += [member for member in "ab" if type(line.get(member)) is not list or not all(map(number, line[member]))]
        bad += [] if line.get("vd") in (1, 2) else ["vd"]
        # Without vc the judge takes it that the trial has no machine c, and never asks for it.
        bad += [] if "vc" in line and line["vc"] in (1, 2, None) else ["vc"]
    return f"not as agreed: {', '.join(bad)}" if bad else None


def read(path):
    """The objects of a file, one on each line. Raises ValueError when it cannot be read."""
    try:
        with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8") as file:
            rows = [json.loads(line) for line in file]
    except (OSError, EOFError, ValueError, zlib.error) as error:
        raise ValueError(f"{path.name}: {error}") from error
    if not all(type(row) is dict for row in rows):
        raise ValueError(f"{path.name}: a line is no object")
    return rows


def file_problems(folder, name):
    """What is not as agreed in the answers and steps of one trial."""
    try:
        for count, line in enumerate(read(folder / f"answers-{name}.jsonl.gz"), 1):
            if problem := answer_problem(line):
                yield f"answers-{name}: line {count}: {problem}"
    except ValueError as error:
        yield str(error)
    try:
        for count, line in enumerate((folder / f"steps-{name}.txt").read_text(encoding="utf-8").splitlines(), 1):
            found = STEP_LINE.fullmatch(line)
            if not found or found[1] not in STEPS:
                yield f"steps-{name}: line {count} is no step of a, b, c or d"
    except (OSError, ValueError) as error:
        yield f"steps-{name}: {error}"


def problems(folder):
    """Everything that is wrong with the form of the record in a folder."""
    folder = Path(folder)
    try:
        planned = {row["trial"]: row for row in read(folder / "plan.jsonl")}
        began = [row["trial"] for row in read(folder / "plan.jsonl")]
        rows = read(folder / "trials.jsonl")
    except (ValueError, KeyError) as error:
        return [str(error)]
    names = [row.get("trial") for row in rows]
    found = [] if began else ["no trial began"]
    if sorted(map(str, names)) != sorted(map(str, began)):
        found.append("the trials that began and the lines of trials.jsonl are not the same")
    if len(set(names)) < len(names):
        found.append("two lines for one trial")
    for row in rows:
        found += [f"{row.get('trial')}: {problem}" for problem in (*trial_problems(row), *plan_problems(row, planned))]
        if text(row.get("trial")) and NAME.fullmatch(row["trial"]):
            found += file_problems(folder, row["trial"])
    return found


def not_counted(folder, build=None):
    """Why the trials of a folder prove nothing, whatever the judge says of them."""
    found = []
    for row in read(Path(folder) / "trials.jsonl"):
        if row.get("helped") != []:
            found.append(f"{row.get('trial')}: " + (", ".join(row["helped"] or ()) or "nobody looked if it was helped"))
        if build and row.get("build") != build:
            found.append(f"{row.get('trial')}: it ran on build {row.get('build')}, and not on {build}")
    return found


def not_ended(folder):
    """Changes that Virtax itself calls unfinished when the told time was over. Each is red, whatever
    the judge says: the answers of a change that hangs half done can all be right, or missing."""
    return [f"{row['trial']}: still {row['state']}, {row['ends_within_s']} s after it was last asked or hit"
            for row in read(Path(folder) / "trials.jsonl") if row.get("ended") is False]


def append(path, row):
    """Adds one line, and returns only when it is on the disk."""
    with open(path, "a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")
        file.flush()
        os.fsync(file.fileno())


def begin(folder, name, promise):
    """Notes that a trial begins, and what it promises. Refuses a name that was used: no trial is run again."""
    if not NAME.fullmatch(name):
        raise ValueError(f"{name} is no name for a trial")
    path = Path(folder) / "plan.jsonl"
    if path.exists() and name in (row["trial"] for row in read(path)):
        raise ValueError(f"trial {name} has begun before")
    append(path, {"trial": name, "promise": promise, "at_ns": time.monotonic_ns()})


def empty(name, why, promise="memory"):
    """The line of a trial of which nothing is known. The judge must call it unknown."""
    return {"format": FORMAT, "trial": name, "seed": None, "shape": "unknown", "asked": "commit", "planned": "none",
            "kind": "none", "aim": None, "ripple": None, "limit_s": None, "ends_within_s": None, "ended": None, "called_off": None, "build": None, "reset": None, "restarts": None, "asleep": None, "because": None, "helped": None, "promise": promise, "target": None, "hit_ns": None, "step_at_hit": None, "began_ns": None,
            "said_done_ns": None, "caller_exit": None, "calls": [], "state": "unknown", "members": None, "memory_lost": None, "same_change": None,
            "left_over": None, "why": why, "verdict": None}


def close(folder):
    """Gives every trial that began and has no line one that says so. Returns their names."""
    folder = Path(folder)
    path = folder / "trials.jsonl"
    there = {row["trial"] for row in read(path)} if path.exists() else set()
    lost = [row for row in read(folder / "plan.jsonl") if row["trial"] not in there]
    for row in lost:
        append(path, empty(row["trial"], "the program of the trial ended before its line was written", row["promise"]))
    return [row["trial"] for row in lost]


def main(words):
    if words[:1] not in (["check"], ["close"], ["counts"], ["ended"]) or len(words) not in ((2, 3) if words[0] == "counts" else (2,)):
        sys.exit(__doc__[__doc__.index("usage:"):].split("\n\n")[0])
    if words[0] == "close":
        print(f"lines added for trials that were cut off: {close(words[1]) or 'none'}")
        return 0
    if words[0] == "counts":
        found = not_counted(*words[1:])
        print("\n".join(f"NOT COUNTED {one}" for one in found) or "no trial had help: each may be counted")
        return 1 if found else 0
    if words[0] == "ended":
        found = not_ended(words[1])
        print("\n".join(f"RED {one}" for one in found) or "each change that was watched came to its end")
        return 1 if found else 0
    found = problems(words[1])
    print("\n".join(found[:50]) or "the record is well formed. This does not say that the trials passed")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
