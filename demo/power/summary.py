"""Puts the two fates of each instant side by side, and checks the test itself.

Reads every HOW-PART.jsonl and HOW.steps of FOLDER. Prints one JSON object.
Exit code 0: each machine gave a verdict, each planted fault was found by the
fate that must find it, and the fixed upgrade and its undo passed everywhere.
usage: summary.py FOLDER [LINK]
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

AGES, FATES = (0, 8, 50), ("kill", "power")
PAIRS = {("passed", "passed"): "both pass", ("failed", "passed"): "only the kill fails",
         ("passed", "failed"): "only the power cut fails", ("failed", "failed"): "both fail"}
REAL, PLANTED = ("now", "before"), ("cut", "config", "page", "part")
UNDO = "undo"                             # the fixed upgrade again, with an undo after it was stopped
LIMITS = [
    "One state of the disk for each save, not every order of writes that a power cut could leave.",
    "A copy of a disk holds every write that Linux had handed to it. A real disk can also lose writes "
    "that it had taken but not flushed. That is not tried.",
    "After a power cut nginx is back at the old key exchange. That is safe, and it is not an upgrade that was kept.",
    "nginx is started by the machine's start command. The machine has no systemd.",
    "Nested: a GitHub runner, one Virtax server. It is one small nginx with its customers in the same machine.",
]


def read(folder):
    """Every row that power.py and clean.py wrote to this folder. sleep.py may write
    there too: its rows have no fate, and slept.py reads them."""
    rows = []
    for file in sorted(folder.glob("*-*.jsonl")):
        if file.name.startswith("sleep-"):
            continue
        rows += [json.loads(line) for line in file.read_text().splitlines()]
    return rows


def steps(folder):
    """{HOW: how many steps the change has}"""
    return {file.stem: len(json.loads(file.read_text())) for file in folder.glob("*.steps")}


def pairs(rows):
    """{(how, number, age): (row of the kill, row of the power cut)}. None for a side that is
    missing. Ends with an error if one machine has two records."""
    sides = defaultdict(dict)
    for row in rows:
        if row["fate"] in FATES:
            key = row["how"], row["number"], row["age"]
            if row["fate"] in sides[key]:
                raise SystemExit(f"two records for {key}")
            sides[key][row["fate"]] = row
    return {key: (side.get("kill"), side.get("power")) for key, side in sorted(sides.items())}


def became(kill, power):
    """How the two fates of one instant compare, in words. "unknown" when one has no verdict."""
    if not kill or not power:
        return "unknown"
    return PAIRS.get((kill["state"], power["state"]), "unknown")


def table(together):
    """How each pair ended, for each kind of change and each age of the save."""
    counts = defaultdict(Counter)
    for (how, _, age), sides in together.items():
        counts[how, age][became(*sides)] += 1
    return [{"how": how, "age": age, **count} for (how, age), count in sorted(counts.items())]


def on_disk(rows):
    """What had reached the disk, by the age of the save."""
    found = defaultdict(lambda: {"unsynced_file": Counter(), "upgrade_files": Counter(), "journal_recovered": 0,
                                 "switch_left_on": 0, "folder_has_name_of_new_nginx": 0, "machines": 0})
    for row in rows:
        if row["fate"] != "power" or not row["facts"]:
            continue
        facts, one = row["facts"], found[row["age"]]
        one["machines"] += 1
        one["unsynced_file"][facts["loose"]] += 1
        one["journal_recovered"] += any("recovery complete" in line for line in facts["journal"])
        one["upgrade_files"].update(file["is"] for file in facts["left_over"] if "is" in file)
        one["switch_left_on"] += any(file.get("says_upgraded", False) for file in facts["left_over"])
        one["folder_has_name_of_new_nginx"] += any(file["has_name_of_this_nginx"] for file in facts["left_over"])
    return {str(age): found[age] for age in sorted(found)}


def failures(together):
    """Every pair that did not pass on both sides, in words."""
    return [{"how": how, "number": number, "age": age, "became": became(*sides),
             "step": next(side for side in sides if side)["step"],
             **{fate: side and side["words"] for fate, side in zip(FATES, sides)}}
            for (how, number, age), sides in together.items() if became(*sides) != "both pass"]


def checks(rows, together, known):
    """Whether the test itself is whole: nothing is missing, the control passes, and each
    planted fault was found by the fate that must find it."""
    ended = defaultdict(Counter)
    for (how, _, _), sides in together.items():
        ended[how][became(*sides)] += 1
    expected = {how: (count + 1) * (1 if how == UNDO else len(AGES)) for how, count in known.items()}
    clean = [row for row in rows if row["fate"] == "restart"]
    # What the power cuts said of each planted fault.
    words = {how: " ".join(sides[1]["words"] for (one, _, _), sides in together.items() if one == how and sides[1])
             for how in PLANTED}
    return {
        "every_step_has_both_fates": {how: ended[how].total() for how in known} == expected
        and all(kill and power for kill, power in together.values()) and set(known) == {*REAL, UNDO, *PLANTED},
        "every_machine_has_a_verdict": all(row["state"] in ("passed", "failed") for row in rows),
        "clean_restart_passes": [row["state"] for row in clean] == ["passed"],
        "fixed_upgrade_passes": set(ended["now"]) == {"both pass"},
        "undo_works": set(ended[UNDO]) == {"both pass"},
        "planted_kill_fault_found": ended["cut"]["only the kill fails"] > 0,
        "planted_start_fault_found": ended["config"]["only the power cut fails"] > 0
        and ended["config"]["both fail"] + ended["config"]["only the kill fails"] == 0
        and "nginx does not start" in words["config"],
        "planted_page_fault_found": "a new customer: wrong page" in words["page"],
        "planted_part_fault_found": "the upgrade cannot be run again" in words["part"],
    }


def summarize(folder, link=None):
    """The whole result as one object. `link` is the address of the run."""
    rows, known = read(folder), steps(folder)
    together = pairs(rows)
    said = checks(rows, together, known)
    return {"format": "power 1", "run": link, "ok": all(said.values()), "checks": said,
            "steps": known, "machines": dict(Counter(row["fate"] for row in rows)),
            "pairs": table(together), "on_the_disk": on_disk(rows), "not_both_pass": failures(together),
            "limits": LIMITS}


if __name__ == "__main__":
    SAID = summarize(Path(sys.argv[1]), *sys.argv[2:3])
    print(json.dumps(SAID, indent=1))
    sys.exit(0 if SAID["ok"] else 1)
