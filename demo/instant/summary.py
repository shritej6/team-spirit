"""What the copies from half-done upgrades show. Every rule here was written
before the runs that it judges (docs/INSTANT.md). Runs on the host, after them.

usage: summary.py walk STEPS CONTROL.worlds FILE.worlds...   every instant of one upgrade
       summary.py points FILE.worlds...                      many copies of a few instants
       summary.py pairs FILE.worlds...                       two kills in a row
       summary.py list FILE.worlds...                        those pairs, as plain.py takes them
       summary.py compare FILE.plain FILE.worlds...          those pairs as plain processes:
                                                             the same steps and verdicts?
       summary.py lines FILE...                              one line for each future, to publish
A .worlds file has the engine's records of one tree of copies.
Prints JSON, and ends with 1 when a check failed. Unknown is never passed.
"""
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from look import short_hash

ENOUGH = 10                               # fewer futures of the rarer kind say nothing
# How often the verdicts are dealt out again, the start of the random numbers, so that each
# run of this file gives the same result, and the limit below which it is not chance.
SHUFFLES, SEED, SURE = 10_000, 1, 0.01
GOES_ON, KILLED, ALONE = 0, 1, 2


def apart(note):
    """(the words, the facts). The words can have several lines: what a program said."""
    words, _, facts = note.rpartition("\n")
    return (words, json.loads(facts)) if facts.startswith("{") else (note, {})


def futures(path):
    """The futures of one file with a verdict, and how many have none. A machine that was
    only copied further is no future: it is the parent of others."""
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    parents, found, unknown = {row["parent"] for row in rows}, [], 0
    for row in rows:
        if row["state"] in ("passed", "failed"):
            words, facts = apart(row["note"])
            found.append({"file": Path(path).stem, "world": row["world"], "passed": row["state"] == "passed",
                          "words": words, **facts})
        elif row["world"] not in parents:
            unknown += 1
    return found, unknown


def read(paths):
    """The same for several files together."""
    each = [futures(path) for path in paths]
    return [one for some, _ in each for one in some], sum(unknown for _, unknown in each)


def by(things, key):
    """The things in groups, by what `key` gives for each."""
    groups = defaultdict(list)
    for one in things:
        groups[key(one)].append(one)
    return dict(groups)


def same_state(found, *questions):
    """The futures whose machine was not as it was saved, or not as in the other
    copies of that point. A point is known by a random marker in its memory."""
    wrong, points = [], defaultdict(set)
    for one in found:
        for question in questions:
            if fact := one.get(question):
                points[fact["marker"]].add(fact["state"])
                if fact["changed"]:
                    wrong.append(f"{one['file']} {one['world']}: {', '.join(fact['changed'])} changed")
    return wrong + [f"point {marker}: its copies differ" for marker, states in points.items() if len(states) > 1]


def false_passes(found):
    """Passed, while nginx's main process had crashed and only looked alive."""
    return sum(one["passed"] and one.get("crash", {}).get("hidden", False) for one in found)


def crash_times(found):
    """Seconds after the kill at which nginx's main process was gone, and at which
    the verdict was ready: the least, the middle and the most."""
    times = {what: [one["crash"][what] for one in found if one.get("crash", {}).get(what) is not None]
             for what in ("gone", "verdict")}
    return {what: [min(some), round(statistics.median(some), 3), max(some)] for what, some in times.items() if some}


def checks(**wrong):
    """Each check with what is wrong, and whether all is well."""
    return {"ok": not any(wrong.values()),
            "checks": {name: {"ok": not why, **({"wrong": why[:20]} if why else {})} for name, why in wrong.items()}}


def _instant(number, step, some, whole, ending):
    """What is wrong at one step: both copies there, held, and the right end."""
    wrong = {"both_ways": [], "half_done": [], "ends_like_undisturbed": []}
    here = f"step {number}, {step}"
    ways = {one["here"]["answer"]: one for one in some}
    if not {KILLED, ALONE} <= ways.keys() or len({one["here"]["marker"] for one in some}) != 1:
        wrong["both_ways"].append(f"{here}: the answers are {sorted(ways)}")
    for one in some:
        if one["here"]["name"] != step or not any(
                held and held.startswith("t held") for held in one["here"]["found"]["upgrade"]):
            wrong["half_done"].append(f"{here}: {one['here']['name']}, {one['here']['found']['upgrade']}")
        if one["here"]["answer"] != KILLED and (
                one["here_steps"]["hash"] != whole or one["ending"] != ending or not one["passed"]):
            wrong["ends_like_undisturbed"].append(f"{here}: {one['words']}")
    return wrong


def walk(steps, control, paths):
    """Every step of one upgrade, as an instant that was saved. `control` has one upgrade
    that nobody saved: the copies that go on must take its steps and leave its files."""
    found, unknown = read(paths)
    (quiet,), none = futures(control)
    whole, wrong = short_hash("\n".join(steps)), defaultdict(list)
    at = by(found, lambda one: one["here"]["step"])
    for number, step in enumerate(steps, 1):
        for name, why in _instant(number, step, at.get(number, []), whole, quiet["ending"]).items():
            wrong[name] += why
    killed = [one for one in found if one["here"]["answer"] == KILLED]
    alone = [one for one in found if one["here"]["answer"] != KILLED]
    nginx_held = {one["here"]["step"] for one in killed
                  if any(held and not held.startswith(("S held by 0", "R held by 0"))
                         for held in one["here"]["found"]["nginx"])}
    return {"instants": len(at), "steps": len(steps), "with_nginx_held": len(nginx_held),
            "false_passes": false_passes(found),
            "goes_on": {"passed": sum(one["passed"] for one in alone), "futures": len(alone)},
            "killed_here": {"passed": sum(one["passed"] for one in killed), "futures": len(killed),
                            "failed_at": sorted(one["here"]["step"] for one in killed if not one["passed"])},
            **checks(a_verdict_in_each=[f"{unknown + none} without"] if unknown + none else [],
                     as_saved=same_state(found, "here"),
                     undisturbed=[] if quiet["passed"] and quiet["here_steps"]["hash"] == whole else [quiet["words"]],
                     **wrong)}


def unevenness(counts):
    """High when the passed futures gather in few points. `counts`: (passed, all)."""
    return sum(passed * passed / every for passed, every in counts)


def by_chance(strata):
    """How often points that do not matter look as uneven as these: the verdicts
    are dealt out again at random, inside each runner. `strata`: for each runner
    the (passed, all) of its points."""
    dice, seen = random.Random(SEED), sum(map(unevenness, strata))
    decks = [[1] * sum(p for p, _ in points) + [0] * sum(n - p for p, n in points) for points in strata]
    as_uneven = 0
    for _ in range(SHUFFLES):
        total = 0.0
        for deck, points in zip(decks, strata):
            dice.shuffle(deck)
            start, counts = 0, []
            for _, every in points:
                counts.append((sum(deck[start:start + every]), every))
                start += every
            total += unevenness(counts)
        as_uneven += total >= seen - 1e-9
    return (as_uneven + 1) / (SHUFFLES + 1)


def decided(strata):
    """When the outcome is decided: before the save, after it, or both."""
    points = [point for stratum in strata for point in stratum]
    passed, every = (sum(column) for column in zip(*points))
    mixed = sum(0 < p < n for p, n in points)
    rare = min(passed, every - passed)
    said = {"points": len(points), "futures": every, "passed": passed, "points_with_both_results": mixed,
            "points_all_passed": sum(p == n for p, n in points), "points_all_failed": sum(p == 0 for p, _ in points)}
    if rare < ENOUGH:
        return {**said, "answer": "too few to say" if rare else "no difference seen"}
    chance = by_chance(strata)
    answer = ("before the save" if not mixed else
              "after the save" if chance >= SURE else "before and after the save")
    return {**said, "as_uneven_by_chance": round(chance, 4), "answer": answer}


def points(paths):
    """When is the outcome decided? For all runners together, and for each by itself. A file
    is called RUNNER--NAME, and a point is one place in one file."""
    found, unknown = read(paths)
    runners = by(found, lambda one: one["file"].partition("--")[0])
    strata = [[(sum(one["passed"] for one in some), len(some))
               for some in by(mine, lambda one: (one["file"], one["place"])).values()]
              for mine in runners.values()]
    notes = {words: len(some) for words, some in by(found, lambda one: one["words"]).items()}
    return {**decided(strata), "words": notes, "false_passes": false_passes(found), "seconds": crash_times(found),
            "runners": {name: decided([points]) for name, points in zip(runners, strata)},
            **checks(a_verdict_in_each=[f"{unknown} without"] if unknown else [],
                     as_saved=same_state([one for one in found if "marker" in one["copy"]], "copy"))}


def _second(first, some):
    """What is missing among the kills of the second upgrade after step `first`:
    its steps are those of the one future in which it ended."""
    whole = [one for one in some if not one["again_steps_killed"]]
    kills = {one["again"]["step"]: one for one in some if one["again_steps_killed"]}
    if len(whole) != 1:
        return [f"after step {first}: {len(whole)} second upgrades ended"]
    count, missing = whole[0]["again_steps"]["count"], []
    names = [kills[number]["again"]["name"] for number in sorted(kills)]
    if sorted(kills) != list(range(1, count + 1)):
        missing.append(f"after step {first}: kills at {len(kills)} of {count} steps")
    elif short_hash("\n".join(names)) != whole[0]["again_steps"]["hash"]:
        missing.append(f"after step {first}: the kills are of other steps")
    return missing


def pairs(paths):
    """The second upgrade killed at every step, after a kill of the first at each step."""
    found, unknown = read(paths)
    firsts = [one for one in found if one["first"]["answer"] == KILLED]
    for one in firsts:
        one["again_steps_killed"] = one.get("again", {}).get("answer") == KILLED
    singles = [one for one in firsts if not one["again_steps_killed"]]
    both = [one for one in firsts if one["again_steps_killed"]]
    missing = []
    for first, some in sorted(by(firsts, lambda one: one["first"]["step"]).items()):
        if any("again" in one for one in some):      # else the first kill failed alone
            missing += _second(first, some)
    failing = [{"first": one["first"]["step"], "again": one["again"]["step"], "words": one["words"]}
               for one in both if not one["passed"]]
    return {"first_kills": sorted({one["first"]["step"] for one in firsts}),
            "one_kill": {"futures": len(singles), "passed": sum(one["passed"] for one in singles)},
            "two_kills": {"futures": len(both), "passed": len(both) - len(failing), "failing": failing},
            "false_passes": false_passes(found),
            **checks(a_verdict_in_each=[f"{unknown} without"] if unknown else [], every_step=missing,
                     as_saved=same_state(found, "first", "again"))}


def compare(plain, paths):
    """Each pair of kills that ran as plain processes, against its copy: the verdict and
    the words must be equal."""
    copies = {(one["first"]["step"], one["again"]["step"]): one for one in read(paths)[0]
              if one.get("again", {}).get("answer") == KILLED}
    other, tried = [], [json.loads(line) for line in Path(plain).read_text().splitlines()]
    for one in tried:
        copy = copies.get(tuple(map(int, one["number"].split(","))))
        if copy is None or (copy["passed"], copy["words"]) != (one["passed"], one["note"]):
            other.append(f"{one['number']}: {one['note']}, and not {copy and copy['words']}")
    return {"tried": len(tried), "the_same": len(tried) - len(other),
            **checks(the_same=other, all_tried=[] if len(tried) == len(copies) else [f"{len(copies)} copies"])}


def lines(paths):
    """Each future as it came, with the file that it is from."""
    for path in map(Path, paths):
        rows = [json.loads(row) for row in path.read_text().splitlines()]
        split = {row["parent"] for row in rows}
        for row in rows:
            words, facts = apart(row.pop("note"))
            if row["world"] not in split:                       # one that was split has no verdict
                yield {"from": path.stem, **row, "note": words, **({"facts": facts} if facts else {})}


def main(what, *words):
    """Runs one of the usages above, and returns the exit code."""
    if what == "lines":
        for line in lines(words):
            print(json.dumps(line))
        return 0
    if what == "list":
        print("\n".join(f"{one['first']['step']},{one['again']['step']}" for one in read(words)[0]
                        if "again" in one and one["again"]["answer"] == KILLED))
        return 0
    if what == "walk":
        said = walk(json.loads(Path(words[0]).read_text()), words[1], words[2:])
    elif what == "compare":
        said = compare(words[0], words[1:])
    else:
        said = {"points": points, "pairs": pairs}[what](words)
    print(json.dumps(said, indent=1))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
