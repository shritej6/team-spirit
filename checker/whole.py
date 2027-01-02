"""The judge of `vx change`: one change on several machines, all of them or none.

It reads only the records of the trials and shares no code with the program that makes
them, nor with Virtax. A rule is broken, kept or unknown. Unknown never counts as passed.

usage: python3 -m checker.whole FOLDER... [--trial NAME]

A FOLDER holds plan.jsonl, trials.jsonl and, for each trial, answers-NAME.jsonl.gz,
others-NAME.jsonl.gz and steps-NAME.txt.
Prints JSON. Exit code 0: every trial passed. 1: a rule is broken. 2: no rule is broken,
but something is unknown, or there is no trial.

R1  An answered add is at the end in both members, once.
R2  Both members of an answer have one version, and end on the side that was decided.
R3  No old answer begins after a new one ended.
R4  No count of a member comes twice or goes back: only one world answers.
R5  No connection that was open at the begin is lost.
R6  "Done" is true: no old answer begins after it. And no command says "done" of a cancelled
    change, or "cancelled" of one that was committed.
R7  The memory of each machine is kept, also of c and d: its `life` stays the same.
R8  Nothing of the change is left over.
R9  Machine c, in a trial that has one, is a member of a committed change. Machine d is never
    one and never changed.

Each trial has a `promise`, and the two are reported apart:
"memory"  The moment of the fault is inside what we promise. All rules are judged.
"no mix"  The moment is random. R5 and R7 are counted and not judged, because a server may be
          lost before the save is whole or after the machine runs again.

What the records must have:
- plan.jsonl gets a line before each trial begins: {"trial": NAME, "promise": PROMISE,
  "at_ns": TIME}. The line in trials.jsonl repeats the promise. So it cannot change afterwards.
- Times are whole nanoseconds of one clock. Version 1 is old, 2 is new.
- An answer has `life` and `seq` of member a, and `life_b` and `seq_b` of member b.
- The file others has what c and d answered, `m` is the machine. A trial with c must have it.
- `n` is another number for each add. A new connection gets a new number `c`.
- The last request is a read, `op` "all", when all adds and the change have ended. It has the
  ids in each member, `a` and `b`, and the version of machine d, `vd`. A trial with a machine c,
  which nobody named in the change, has `vc` there too, null when c gave no answer.
- `caller_exit` is the exit code of `vx change commit`: 0 done, 1 cancelled, 2 not known yet.
  It is null when that command was killed or not used. `calls`, when it is there, has the
  `call` and the `exit` of each command. An `abort` that ends with 0 says "cancelled".
- `members` are the machines in the change at its end, as `vx change status` lists them, with
  the names a, b, c and d.
The lines in a steps file (`change step=STEP id=ID member=MACHINE`) decide nothing. They are
counted, to show which steps the trials reached.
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
# What a trial promises, and the rules that are then counted but not judged.
NOT_JUDGED = {"memory": (), "no mix": ("R5", "R7")}
VERDICTS = ("passed", "failed", "unknown")


class Unreadable(ValueError):
    """A record that is missing or not as agreed."""


class Findings:
    """What is wrong in one trial. Keeps the first text for each rule."""

    def __init__(self):
        self.broken, self.unknown, self.counted = {}, {}, {}

    def breaks(self, rule, text):
        self.broken.setdefault(rule, text)

    def cannot_tell(self, rule, text):
        self.unknown.setdefault(rule, text)

    def only_count(self, rules):
        """Takes these rules out of the verdict, and keeps what was found."""
        for rule in rules:
            broken, unknown = self.broken.pop(rule, None), self.unknown.pop(rule, None)
            self.counted[rule] = "broken" if broken else "unknown" if unknown else "kept"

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


def read_others(path):
    """What machines c and d answered, or None when nobody asked them."""
    if not path.exists():
        return None
    for line in (lines := read_lines(path)):
        need(line.get("m") in ("c", "d") and type(line.get("ok")) is bool and whole(line.get("t1")),
             "an answer of c or d without m, ok or t1")
        need(not line["ok"] or type(line.get("life")) is str and line["life"], "an answer of c or d without life")
    return [line for line in lines if line["ok"]]


def steps_seen(path):
    """The steps in the log lines of a trial. They only show what was tried, and decide nothing."""
    try:
        return set(re.findall(r"\bstep=(\w+)", path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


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
    done, side = trial.get("said_done_ns"), SIDES.get(trial["state"])
    said = [("commit", trial.get("caller_exit"))]
    said += [(call.get("call"), call.get("exit")) for call in trial.get("calls") or ()]
    if side == NEW and (("commit", 1) in said or ("abort", 0) in said):
        found.breaks("R6", "a command said cancelled, but the change was committed")
    if side == OLD:
        if done is not None or ("commit", 0) in said:
            found.breaks("R6", "done was said, but the change was cancelled")
        return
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


def r7_of_the_others(trial, others, last, found):
    """Machines c and d keep their memory too, and each must be heard after the change."""
    asked = {"d"} | ({"c"} if last and "vc" in last else set())
    if others is None:
        return found.cannot_tell("R7", "nobody wrote down what c and d answered") if "c" in asked else None
    for machine in sorted(asked | {line["m"] for line in others}):
        heard = [line for line in others if line["m"] == machine]
        if len({line["life"] for line in heard}) > 1:
            found.breaks("R7", f"the life of {machine} changed: its memory was not kept")
        if not any(line["t1"] > max(moments(trial)) for line in heard):
            found.cannot_tell("R7", f"machine {machine} says nothing after the change")


def r8_nothing_left(trial, found):
    left = trial.get("left_over")
    if type(left) is not list:
        return found.cannot_tell("R8", "nobody looked for what is left over")
    if left:
        found.breaks("R8", f"left over: {', '.join(map(str, left))}")


def r9_the_right_machines(trial, last, found):
    members = trial.get("members")
    if type(members) is not list or not {"a", "b"} <= set(map(str, members)) <= set("abcd"):
        found.cannot_tell("R9", "no list of members with a and b")
    elif "d" in members:
        found.breaks("R9", "machine d was taken into the change")
    # A change that is cancelled early may end before c is asked for.
    elif SIDES.get(trial["state"]) == NEW and last and "vc" in last and "c" not in members:
        found.breaks("R9", "the change was committed, but machine c did not join")
    if last is None or not whole(last.get("vd")):
        found.cannot_tell("R9", "no last read shows the version of machine d")
    elif last["vd"] != OLD:
        found.breaks("R9", "machine d was changed")


ON_ANSWERS = (r1_answers_are_kept, r2_all_or_none, r3_never_back, r4_one_world,
              r5_connections_live, r6_done_is_true, r7_memory_is_kept)


# One trial

def moments(trial):
    """When the change began, was hit, and was called done, as far as the trial has them."""
    return [trial[field] for field in ("began_ns", "hit_ns", "said_done_ns") if trial.get(field) is not None]


def last_read(trial, good):
    """The read that shows how it ended: after every answered add, and after the change."""
    reads = [line for line in good if line["op"] == "all"]
    after = [line["t1"] for line in good if line["op"] == "add"]
    after += moments(trial)
    return reads[-1] if reads and reads[-1]["t0"] > max(after) else None


def check_trial(trial):
    """Refuses a trial whose own line is not as agreed."""
    need(trial.get("format") == "whole 1", "the format is not 'whole 1'")
    need(whole(trial.get("began_ns")), "no began_ns")
    for field in ("hit_ns", "said_done_ns", "caller_exit"):
        need(trial.get(field) is None or whole(trial[field]), f"{field} is no whole number")
    need(type(trial.get("state")) is str, "no state")
    calls = trial.get("calls") or []
    need(type(calls) is list and all(type(call) is dict for call in calls), "calls is no list of calls")
    done = trial.get("said_done_ns")
    need(done is None or done >= trial["began_ns"], "done was said before the begin")


def check_promise(trial, planned, found):
    """The promise must be written down once, before the begin, and stay the same."""
    promise = trial.get("promise")
    if promise not in list(NOT_JUDGED):
        found.cannot_tell("record", "no promise, 'memory' or 'no mix'")
    elif len(planned) != 1:
        found.cannot_tell("record", f"it has {len(planned)} lines in plan.jsonl, and not one")
    elif planned[0].get("promise") != promise:
        found.cannot_tell("record", f"the promise changed from {planned[0].get('promise')} to {promise}")
    elif not whole(planned[0].get("at_ns")) or planned[0]["at_ns"] >= trial["began_ns"]:
        found.cannot_tell("record", "the promise was not written down before the begin")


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


def judge(trial, folder, planned):
    """The findings for one trial, and what is only measured."""
    found, last, lines, others = Findings(), None, [], None
    try:
        check_trial(trial)
    except Unreadable as error:
        found.cannot_tell("record", str(error))
        return found, {}
    if trial["state"] not in SIDES:
        found.cannot_tell("record", f"the change has not ended: {trial['state']}")
    check_promise(trial, planned, found)
    r8_nothing_left(trial, found)
    try:
        lines = read_answers(folder / f"answers-{trial['trial']}.jsonl.gz")
        last = judge_answers(trial, lines, found)
    except Unreadable as error:
        found.cannot_tell("record", str(error))
        r6_done_is_true(trial, [], [], None, found)     # a false "done" needs no answers
    try:
        others = read_others(folder / f"others-{trial['trial']}.jsonl.gz")
        r7_of_the_others(trial, others, last, found)
    except Unreadable as error:
        found.cannot_tell("R7", str(error))
    r9_the_right_machines(trial, last, found)
    if trial.get("promise") == "no mix":
        found.only_count(NOT_JUDGED["no mix"])
    heard = "".join(sorted({line["m"] for line in others or ()}))
    return found, {**measured(trial, lines, last), "memory_of": "ab" + heard}


def measured(trial, lines, last):
    """What no rule judges: adds without an answer, and the longest wait."""
    lost = {line["n"] for line in lines if line["op"] == "add" and not line["ok"]}
    waits = [line["t1"] - line["t0"] for line in lines if line["ok"] and line["t1"] >= trial["began_ns"]]
    return {"answered": sum(line["ok"] and line["op"] == "add" for line in lines), "unanswered": len(lost),
            "has_c": "vc" in last if last else None, "unanswered_but_there": len(lost & {*last["a"], *last["b"]}) if last else None,
            "longest_wait_ms": max(waits) / 1e6 if waits else None}


# All trials

def missing(names, planned, folder):
    """Trials that must have begun but have no line: planned ones, files without a line, and gaps
    in the numbers."""
    files = planned | {match[1] for path in folder.iterdir()
             if (match := re.fullmatch(r"(?:answers|steps)-(.+?)\.(?:jsonl\.gz|txt)", path.name))}
    numbers = defaultdict(set)
    for name in names | files:
        if match := re.fullmatch(r"(.*?)(\d+)", name):
            numbers[match[1], len(match[2])].add(int(match[2]))
    gaps = {f"{start}{number:0{width}}" for (start, width), seen in numbers.items()
            if max(seen) - min(seen) < 10**6 for number in range(min(seen), max(seen)) if number not in seen}
    return sorted((files | gaps) - names)


def read_plan(folder):
    """The lines of plan.jsonl for each trial. Without the file no trial has one."""
    planned = defaultdict(list)
    try:
        for line in read_lines(folder / "plan.jsonl"):
            planned[str(line.get("trial"))].append(line)
    except Unreadable:
        return defaultdict(list)
    return planned


def read_folder(folder, only=None):
    """Yields each trial's name, its line, and its findings with what is measured."""
    trials = read_lines(folder / "trials.jsonl")
    need(all(type(trial.get("trial")) is str and re.fullmatch(r"[\w-]+", trial["trial"]) for trial in trials),
         "trials.jsonl: a line without the name of a trial")
    names = Counter(trial["trial"] for trial in trials)
    need(all(count == 1 for count in names.values()), "trials.jsonl: two lines for one trial")
    planned = read_plan(folder)
    for trial in trials:
        if only in (None, trial["trial"]):
            yield trial["trial"], trial, *judge(trial, folder, planned.get(trial["trial"], []))
    for name in missing(set(names), set(planned), folder) if only is None else ():
        found = Findings()
        found.cannot_tell("record", "it has no line in trials.jsonl")
        yield name, {}, found, {}


def summary(trials):
    """How the trials of each promise ended. They are never added together here.

    `counted` has the rules that the promise leaves out: broken, kept or unknown."""
    said = {}
    for promise in (*NOT_JUDGED, None):
        these = [trial for trial in trials if trial["promise"] == promise]
        if not these and promise is None:
            continue
        kinds, counted = defaultdict(Counter), defaultdict(Counter)
        for trial in these:
            kinds[trial["kind"]][trial["verdict"]] += 1
            for rule, found in trial["counted"].items():
                counted[rule][found] += 1
        ends = Counter(trial["verdict"] for trial in these)
        said[promise or "none"] = {"trials": len(these), **{end: ends[end] for end in VERDICTS},
                                   "kinds": kinds, "counted": counted}
    return said


def report(folders, only=None):
    """All that is found, ready for JSON."""
    trials, problems, hits, steps = [], [], Counter(), Counter()
    for folder in map(Path, folders):
        try:
            for name, trial, found, numbers in read_folder(folder, only):
                promise = trial.get("promise")
                trials.append({"trial": name, "promise": promise if promise in list(NOT_JUDGED) else None,
                               "kind": str(trial.get("kind")), "verdict": found.verdict(),
                               "broken": sorted(found.broken), "why": found.broken, "unknown": found.unknown,
                               "counted": found.counted, **numbers})
                hits[str(trial.get("step_at_hit"))] += 1
                steps.update(steps_seen(folder / f"steps-{name}.txt"))
        except (Unreadable, OSError) as error:
            problems.append(f"{folder.name}: {error}")
    seen = Counter(trial["trial"] for trial in trials)
    problems += [f"{name} is in more than one folder" for name, count in seen.items() if count > 1]
    if not trials:
        problems.append("there is no trial")
    ends = Counter(trial["verdict"] for trial in trials)
    return {"ok": not problems and ends["passed"] == len(trials), "trials": len(trials),
            **{end: ends[end] for end in VERDICTS}, "promises": summary(trials),
            "broken_rules": Counter(rule for trial in trials for rule in trial["broken"]),
            "step_at_hit": hits, "steps_seen": steps, "problems": problems, "each": trials}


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
