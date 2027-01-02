"""Puts the fates of each instant side by side, counts, and checks the test itself.

Reads every HOW-PART.jsonl and HOW-PART.steps of FOLDER. Prints one JSON object.
Exit code 0: every chosen step has every fate with a verdict, each planted fault was
found, and the control passed. What the real updates did is a result, not a check.
usage: together.py FOLDER [LINK]
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

AGES = (0, 8)
FATES = {0: ("kill", "power", "end"), 8: ("kill", "power")}
REAL, PLANTED = ("apt", "unsafe", "module", "module-unsafe"), ("config", "page", "status")
BECAME = {("passed", "passed"): "both pass", ("failed", "passed"): "only the kill fails",
          ("passed", "failed"): "only the power cut fails", ("failed", "failed"): "both fail"}


def read(folder):
    """Every row that packages.py wrote to this folder."""
    rows = []
    for file in sorted(folder.glob("*-*.jsonl")):
        rows += [json.loads(line) for line in file.read_text().splitlines()]
    return rows


def plans(folder):
    """{HOW: [the plan of each part]}"""
    found = defaultdict(list)
    for file in sorted(folder.glob("*-*.steps")):
        found[file.stem.rpartition("-")[0]].append(json.loads(file.read_text()))
    return dict(found)


def instants(rows):
    """{(how, number, age): {fate: row}}. Ends with an error if one machine has two records."""
    found = defaultdict(dict)
    for row in rows:
        if row["fate"] in FATES[0]:
            there = found[row["how"], row["number"], row["age"]]
            if row["fate"] in there:
                raise SystemExit(f"two records for {row['how']} {row['number']} {row['age']} {row['fate']}")
            there[row["fate"]] = row
    return dict(sorted(found.items()))


def became(there):
    """How the kill and the power cut of one instant compare, in words."""
    return BECAME.get(tuple(there[fate]["state"] if fate in there else "missing" for fate in ("kill", "power")), "unknown")


def table(together):
    """How the kill and the power cut of one instant ended, and the update that went on."""
    counts = defaultdict(Counter)
    for (how, _, age), there in together.items():
        counts[how, age][became(there)] += 1
        if "end" in FATES[age]:
            counts[how, age][f"went on: {there['end']['state'] if 'end' in there else 'missing'}"] += 1
    return [{"how": how, "age": age, "instants": sum(count[name] for name in (*BECAME.values(), "unknown")), **count}
            for (how, age), count in sorted(counts.items())]


def met(rows):
    """What the owner meets and can repair, for each fate."""
    counts = defaultdict(Counter)
    for row in rows:
        if row.get("facts"):
            one = counts[row["how"], row["fate"], row["age"]]
            one["machines"] += 1
            one.update(row["facts"]["notes"])
            one["looks healthy and will not start"] += row["facts"]["looks_healthy_and_will_not_start"]
    return [{"how": how, "fate": fate, "age": age, **count} for (how, fate, age), count in sorted(counts.items())]


def differ(together):
    """Instants whose kill and power cut left a real update in two different states."""
    def left(row):
        return row["state"], row["facts"]["notes"]
    return [{"how": how, "number": number, "age": age, "step": there["kill"]["step"],
             **{fate: [there[fate]["state"], *there[fate]["facts"]["notes"]] for fate in ("kill", "power")}}
            for (how, number, age), there in together.items()
            if how in REAL and all(there.get(fate, {}).get("facts") for fate in ("kill", "power"))
            and left(there["kill"]) != left(there["power"])]


def lost(rows):
    """Every machine of a real update that did not pass."""
    return [{name: row[name] for name in ("how", "number", "age", "fate", "step", "time", "state", "words")}
            for row in rows if row["state"] != "passed" and row["how"] in REAL]


def words(rows, how, fate):
    """What was said of all machines of one change and fate, as one text."""
    return " ".join(row["words"] for row in rows if (row["how"], row["fate"]) == (how, fate))


def checks(rows, together, planned):
    """Whether the test itself is whole: nothing is missing, the control passes, and each
    planted fault was found."""
    wanted = {(how, number, age) for how, parts in planned.items()
              for number in range(1, len(parts[0]["chosen"]) + 1) for age in AGES}
    control = {row["how"]: row["state"] for row in rows if row["fate"] == "restart"}
    return {
        "all_kinds_were_tried": set(planned) == {*REAL, *PLANTED},
        "every_part_chose_the_same_steps": all(part["chosen"] == parts[0]["chosen"] for parts in planned.values() for part in parts),
        "every_step_has_every_fate": set(together) == wanted and all(set(there) == set(FATES[age]) for (_, _, age), there in together.items()),
        "every_machine_has_a_verdict": bool(rows) and all(row["state"] in ("passed", "failed") for row in rows),
        "clean_restart_passes": control == dict.fromkeys(REAL, "passed"),
        "planted_settings_found": any(row.get("facts") and row["facts"]["looks_healthy_and_will_not_start"]
                                      for row in rows if row["how"] == "config" and row["fate"] == "kill")
        and "nginx does not start before the repair" in words(rows, "config", "power"),
        "planted_page_found": "while the server runs on: 8 times wrong page" in words(rows, "page", "kill"),
        "planted_list_found": "after the second update not every package is new" in words(rows, "status", "kill"),
    }


def summarize(folder, link=None):
    """The whole result as one object. `link` is the address of the run."""
    rows, planned = read(folder), plans(folder)
    together = instants(rows)
    said = checks(rows, together, planned)
    return {"format": "packages 1", "run": link, "ok": all(said.values()), "checks": said,
            "steps": {how: {"all": [len(part["all"]) for part in parts], "held": len(parts[0]["chosen"])} for how, parts in planned.items()},
            "machines": dict(Counter(row["how"] for row in rows)), "states": dict(Counter(row["state"] for row in rows)),
            "tried_again": sum(bool(row.get("troubles") or row.get("held_again")) for row in rows),
            "instants": table(together), "met": met(rows), "differ": differ(together), "not_passed": lost(rows)}


if __name__ == "__main__":
    SAID = summarize(Path(sys.argv[1]), *sys.argv[2:3])
    print(json.dumps(SAID, indent=1))
    sys.exit(0 if SAID["ok"] else 1)
