"""The judge of `vx change`: one change on several machines, all of them or none.

It reads only the records of the trials and shares no code with the program that makes
them, nor with Virtax. A rule is broken, kept or unknown. Unknown never counts as passed.

usage: python3 -m checker.whole FOLDER... [--trial NAME]

A FOLDER holds trials.jsonl and, for each trial, answers-NAME.jsonl.gz and steps-NAME.txt.
Prints JSON. Exit code 0: every trial passed. 1: a rule is broken. 2: no rule is broken,
but something is unknown, or there is no trial.

R1  An answered add is at the end in both members, once.
R2  Both members of an answer have one version, and end on the side that was decided.
R3  No old answer begins after a new one ended.
R4  No count of a member comes twice or goes back: only one world answers.
R5  No connection that was open at the begin is lost.
R6  "Done" is true: no old answer begins after it, and it is not said of a cancelled change.
R7  The memory of a member is kept: its `life` stays the same.
R8  Nothing of the change is left over.
R9  Machine c joined before a commit, and machine d was never touched.

What the records must have:
- Times are whole nanoseconds of one clock. Version 1 is old, 2 is new.
- An answer has `life` and `seq` of member a, and `life_b` and `seq_b` of member b.
- `n` is another number for each add. A new connection gets a new number `c`.
- The last request is a read, `op` "all", when all adds and the change have ended. It has the
  ids in each member, `a` and `b`, and the version of machine d, `vd`.
- `caller_exit` is the exit code of `vx change commit`: 0 done, 1 cancelled, 2 not known yet.
  It is null when that command was killed or not used.
- `verdict` is null until this judge has spoken. A trial that is noted as failed never passes.
- The machines in a steps file are called a, b, c and d.
"""
import argparse
import gzip
import json
import re
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

OLD, NEW = 1, 2
# The fields of each member in an answer: its version, its life and its count.
MEMBERS = {"a": ("va", "life", "seq"), "b": ("vb", "life_b", "seq_b")}
SIDES = {"committed": NEW, "done": NEW, "aborted": OLD}


class Unreadable(ValueError):
    """A record that is missing or not as agreed."""


class Findings:
    """What is wrong in one trial. Keeps the first text for each rule."""

    def __init__(self):
        self.broken, self.unknown = {}, {}

    def breaks(self, rule, text):
        self.broken.setdefault(rule, text)

    def cannot_tell(self, rule, text):
        self.unknown.setdefault(rule, text)

    def verdict(self):
        return "failed" if self.broken else "unknown" if self.unknown else "passed"


# Reading

def whole(value):
    """Whether it is a whole number. True and False are not."""
    return type(value) is int


def need(good, text):
    if not good:
        raise Unreadable(text)


def once(pairs):
    """An object of JSON in which no field comes twice."""
    need(len(dict(pairs)) == len(pairs), "a field comes twice")
    return dict(pairs)


def read_lines(path):
    """The records of a file, one on each line."""
    try:
        with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8") as file:
            records = [json.loads(line, object_pairs_hook=once) for line in file]
    except (OSError, EOFError, ValueError, RecursionError, zlib.error) as error:
        raise Unreadable(f"{path.name}: {error}") from error
    need(all(type(record) is dict for record in records), f"{path.name}: a line is no object")
    return records


def check_answer(line):
    """Refuses a line of the client that is not as agreed."""
    need(all(whole(line.get(field)) for field in ("c", "t0", "t1")) and line["t0"] <= line["t1"],
         "an answer without a connection or times")
    need(line.get("op") in ("add", "all") and type(line.get("ok")) is bool, "an answer without op or ok")
    need(line["op"] == "all" or whole(line.get("n")), "an add without a number")
    if not line["ok"]:
        return need(type(line.get("err")) is str, "a failed request without err")
    need(line.get("err") is None, "an answer with ok and err")
    for version, life, seq in MEMBERS.values():
        need(type(line.get(version)) is int and line[version] in (OLD, NEW), f"an answer without {version} 1 or 2")
        need(type(line.get(life)) is str and line[life] and whole(line.get(seq)),
             f"an answer without {life} or {seq}")
    if line["op"] == "all":
        need(all(type(line.get(member)) is list and all(map(whole, line[member])) for member in MEMBERS),
             "a read without the ids of a and b")


def read_answers(path):
    """The lines of the client, in the order in which the requests began."""
    lines = read_lines(path)
    for line in lines:
        check_answer(line)
    adds = Counter(line["n"] for line in lines if line["op"] == "add")
    need(all(count == 1 for count in adds.values()), "two adds have the same number")
    return sorted(lines, key=lambda line: line["t0"])


def read_steps(path):
    """Pairs of a step and the machine that took it."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        raise Unreadable(f"{path.name}: {error}") from error
    steps = []
    for line in filter(str.strip, text.splitlines()):
        step, member = re.search(r"\bstep=(\w+)", line), re.search(r"\bmember=(\S+)", line)
        need(step and member and member[1] in "abcd" and len(member[1]) == 1,
             f"{path.name}: a line without a step of a, b, c or d")
        steps.append((step[1], member[1]))
    return steps


# The rules. Each gets the trial, the answers with `ok`, all lines, and the last read or None.

def r1_answers_are_kept(trial, good, lines, last, found):
    if last is None:
        return found.cannot_tell("R1", "no last read after all adds and the change")
    answered = {line["n"] for line in good if line["op"] == "add"}
    sent = {line["n"] for line in lines if line["op"] == "add"}
    for member in MEMBERS:
        there = Counter(last[member])
        if lost := answered - there.keys():
            found.breaks("R1", f"{len(lost)} answered adds are missing in {member}, such as {min(lost)}")
        if twice := [n for n, count in there.items() if count > 1]:
            found.breaks("R1", f"{len(twice)} adds are more than once in {member}, such as {min(twice)}")
        if strange := there.keys() - sent:
            found.cannot_tell("R1", f"{member} has adds without a record, such as {min(strange)}")


def r2_all_or_none(trial, good, lines, last, found):
    for line in good:
        if line["va"] != line["vb"]:
            found.breaks("R2", f"one answer has version {line['va']} of a and {line['vb']} of b")
    if last is None:
        return found.cannot_tell("R2", "no last read shows on which side the members ended")
    side = SIDES.get(trial["state"])
    if side and last["va"] == last["vb"] != side:
        found.breaks("R2", f"the change is {trial['state']}, but both members ended with version {last['va']}")


def r3_never_back(trial, good, lines, last, found):
    for version, _, _ in MEMBERS.values():
        first = min((line["t1"] for line in good if line[version] == NEW), default=None)
        if first is not None and any(line[version] == OLD and line["t0"] > first for line in good):
            found.breaks("R3", f"{version}: an old answer begins after a new one ended")


def r4_one_world(trial, good, lines, last, found):
    for member, (_, life, seq) in MEMBERS.items():
        counts = Counter((line[life], line[seq]) for line in good)
        if any(count > 1 for count in counts.values()):
            found.breaks("R4", f"two answers have the same count of {member}")
        highest, ended, at = {}, sorted(good, key=lambda line: line["t1"]), 0
        for line in good:           # in the order of t0
            while ended[at]["t1"] < line["t0"]:
                before = ended[at]
                highest[before[life]] = max(before[seq], highest.get(before[life], before[seq]))
                at += 1
            if line[seq] < highest.get(line[life], line[seq]):
                found.breaks("R4", f"the count of {member} goes back to {line[seq]}")


def r5_connections_live(trial, good, lines, last, found):
    began, kept = trial["began_ns"], 0
    end = trial.get("said_done_ns") or max(began, trial.get("hit_ns") or 0)
    connections = defaultdict(list)
    for line in lines:
        connections[line["c"]].append(line)
    for name, used in connections.items():
        if used[0]["t0"] > began:
            continue
        after = [line for line in used if line["t1"] >= began]
        if bad := [line for line in after if not line["ok"]]:
            found.breaks("R5", f"connection {name} was open at the begin and is lost: {bad[0]['err']}")
        # A connection with one request ends by itself.
        elif len(used) > 1:
            kept += 1
            if not any(line["t1"] > end for line in after):
                found.cannot_tell("R5", f"connection {name} says nothing after the change")
    if not kept:
        found.cannot_tell("R5", "no connection was in use from before the begin until after the change")


def r6_done_is_true(trial, good, lines, last, found):
    done, state, code = trial.get("said_done_ns"), trial["state"], trial.get("caller_exit")
    if state == "aborted":
        if done is not None or code == 0:
            found.breaks("R6", "done was said, but the change was cancelled")
        return
    if code == 1 and state in SIDES:
        found.breaks("R6", "the command said cancelled, but the change was committed")
    if done is None:
        return found.cannot_tell("R6", "done was never said")
    if any(line["t0"] > done and OLD in (line["va"], line["vb"]) for line in good):
        found.breaks("R6", "an old answer begins after done was said")
    if last is None:
        found.cannot_tell("R6", "no last read after done")


def r7_memory_is_kept(trial, good, lines, last, found):
    for member, (_, life, _) in MEMBERS.items():
        if len({line[life] for line in good}) > 1:
            found.breaks("R7", f"the life of {member} changed: its memory was not kept")
    if last is None:
        found.cannot_tell("R7", "no last read shows the lives after the change")


def r8_nothing_left(trial, found):
    left = trial.get("left_over")
    if type(left) is not list:
        return found.cannot_tell("R8", "nobody looked for what is left over")
    if left:
        found.breaks("R8", f"left over: {', '.join(map(str, left))}")


def r9_the_right_machines(trial, steps, last, found):
    touched = {member for _, member in steps}
    if "d" in touched:
        found.breaks("R9", "machine d was touched")
    if last is None or not whole(last.get("vd")):
        found.cannot_tell("R9", "no last read shows the version of machine d")
    elif last["vd"] != OLD:
        found.breaks("R9", "machine d was changed")
    if not {"a", "b"} <= touched:
        found.cannot_tell("R9", "the steps of a and b are missing")
    # A change that is cancelled early may end before c is asked for.
    elif SIDES.get(trial["state"]) == NEW and ("joined", "c") not in steps:
        found.breaks("R9", "the change was committed, but machine c did not join")


ON_ANSWERS = (r1_answers_are_kept, r2_all_or_none, r3_never_back, r4_one_world,
              r5_connections_live, r6_done_is_true, r7_memory_is_kept)


# One trial

def last_read(trial, good):
    """The read that shows how it ended: after every answered add, and after the change."""
    reads = [line for line in good if line["op"] == "all"]
    after = [line["t1"] for line in good if line["op"] == "add"]
    after += [trial[field] for field in ("began_ns", "hit_ns", "said_done_ns") if trial.get(field) is not None]
    return reads[-1] if reads and reads[-1]["t0"] > max(after) else None


def check_trial(trial):
    """Refuses a trial whose own line is not as agreed."""
    need(trial.get("format") == "whole 1", "the format is not 'whole 1'")
    need(whole(trial.get("began_ns")), "no began_ns")
    for field in ("hit_ns", "said_done_ns", "caller_exit"):
        need(trial.get(field) is None or whole(trial[field]), f"{field} is no whole number")
    need(type(trial.get("state")) is str, "no state")
    done = trial.get("said_done_ns")
    need(done is None or done >= trial["began_ns"], "done was said before the begin")


def judge_answers(trial, lines, found):
    """Rules 1 to 7. Returns the last read."""
    good = [line for line in lines if line["ok"]]
    last = last_read(trial, good)
    before = [line for line in good if line["t1"] < trial["began_ns"]]
    if not before:
        found.cannot_tell("record", "no answer before the begin")
    if any(NEW in (line["va"], line["vb"]) for line in before):
        found.cannot_tell("record", "the new version answered before the begin")
    for rule in ON_ANSWERS:
        rule(trial, good, lines, last, found)
    return last


def judge(trial, folder):
    """The findings for one trial, and what is only measured."""
    found, last, lines = Findings(), None, []
    try:
        check_trial(trial)
    except Unreadable as error:
        found.cannot_tell("record", str(error))
        return found, {}
    if trial["state"] not in SIDES:
        found.cannot_tell("record", f"the change has not ended: {trial['state']}")
    r8_nothing_left(trial, found)
    try:
        lines = read_answers(folder / f"answers-{trial['trial']}.jsonl.gz")
        last = judge_answers(trial, lines, found)
    except Unreadable as error:
        found.cannot_tell("record", str(error))
        r6_done_is_true(trial, [], [], None, found)     # a false "done" needs no answers
    try:
        r9_the_right_machines(trial, read_steps(folder / f"steps-{trial['trial']}.txt"), last, found)
    except Unreadable as error:
        found.cannot_tell("R9", str(error))
    if found.verdict() == "passed" and trial.get("verdict") not in (None, "passed"):
        found.cannot_tell("record", f"its own line says {trial['verdict']}")
    return found, measured(trial, lines, last)


def measured(trial, lines, last):
    """What no rule judges: adds without an answer, and the longest wait."""
    lost = {line["n"] for line in lines if line["op"] == "add" and not line["ok"]}
    waits = [line["t1"] - line["t0"] for line in lines if line["ok"] and line["t1"] >= trial["began_ns"]]
    return {"answered": sum(line["ok"] and line["op"] == "add" for line in lines), "unanswered": len(lost),
            "unanswered_but_there": len(lost & {*last["a"], *last["b"]}) if last else None,
            "longest_wait_ms": max(waits) / 1e6 if waits else None}


# All trials

def missing(names, folder):
    """Trials that must have begun but have no line: files without one, and gaps in the numbers."""
    files = {match[1] for path in folder.iterdir()
             if (match := re.fullmatch(r"(?:answers|steps)-(.+?)\.(?:jsonl\.gz|txt)", path.name))}
    numbers = defaultdict(set)
    for name in names | files:
        if match := re.fullmatch(r"(.*?)(\d+)", name):
            numbers[match[1], len(match[2])].add(int(match[2]))
    gaps = {f"{start}{number:0{width}}" for (start, width), seen in numbers.items()
            if max(seen) - min(seen) < 10**6 for number in range(min(seen), max(seen)) if number not in seen}
    return sorted((files | gaps) - names)


def read_folder(folder, only=None):
    """Yields each trial's name, its line, and its findings with what is measured."""
    trials = read_lines(folder / "trials.jsonl")
    need(all(type(trial.get("trial")) is str and re.fullmatch(r"[\w-]+", trial["trial"]) for trial in trials),
         "trials.jsonl: a line without the name of a trial")
    names = Counter(trial["trial"] for trial in trials)
    need(all(count == 1 for count in names.values()), "trials.jsonl: two lines for one trial")
    for trial in trials:
        if only in (None, trial["trial"]):
            yield trial["trial"], trial, *judge(trial, folder)
    for name in missing(set(names), folder) if only is None else ():
        found = Findings()
        found.cannot_tell("record", "it has no line in trials.jsonl")
        yield name, {}, found, {}


def report(folders, only=None):
    """All that is found, ready for JSON."""
    trials, problems, seen = [], [], Counter()
    counts, kinds, hits = Counter(passed=0, failed=0, unknown=0), defaultdict(Counter), Counter()
    for folder in map(Path, folders):
        try:
            for name, trial, found, numbers in read_folder(folder, only):
                verdict = found.verdict()
                trials.append({"trial": name, "verdict": verdict, "broken": sorted(found.broken),
                               "why": found.broken, "unknown": found.unknown, **numbers})
                seen[name] += 1
                counts[verdict] += 1
                kinds[str(trial.get("kind"))][verdict] += 1
                hits[str(trial.get("step_at_hit"))] += 1
        except (Unreadable, OSError) as error:
            problems.append(f"{folder.name}: {error}")
    problems += [f"{name} is in more than one folder" for name, count in seen.items() if count > 1]
    if not trials:
        problems.append("there is no trial")
    return {"ok": not problems and counts["passed"] == len(trials), "trials": len(trials), **counts,
            "broken_rules": Counter(rule for trial in trials for rule in trial["broken"]),
            "kinds": kinds, "step_at_hit": hits, "problems": problems, "each": trials}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m checker.whole", description="Judge the trials of vx change.")
    parser.add_argument("folder", nargs="+", help="a folder with trials.jsonl")
    parser.add_argument("--trial", help="judge only this one")
    args = parser.parse_args(argv)
    result = report(args.folder, args.trial)
    print(json.dumps(result, indent=1))
    return 1 if result["failed"] else 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
