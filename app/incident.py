"""usage: python3 -m app.incident RUN [FUTURE] [--text]

Makes the report of one failed future, by fixed rules, from what was recorded. RUN is
the folder of a run, or the name of a recorded one. Without FUTURE it is the likeliest
failed one. Prints JSON, or short plain text with --text. Exit code 0: a report was
made. 2: there is no such failed future, or its record cannot be read.

Every statement has a source and one of these kinds:
  observed          it is in a record of the run, or in the program's own text
  calculated        it follows from the records and from what the program does
  suspected         it fits the records, and nothing here proves it
  confirmed cause   a merged fix took it away, and the same tests pass with the fix"""

from __future__ import annotations

import json
import re
import shlex
import sqlite3
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from . import published
from .cluster import ROOT
from .compare import NotComparable, compare
from .lineage import folder, trace
from .programs import PROGRAMS, VERSIONS, Program

OBSERVED, CALCULATED, SUSPECTED, CONFIRMED = "observed", "calculated", "suspected", "confirmed cause"
MISSION, SHOP = "demo/upgrade/mission.py", "demo/pay/shop.py and demo/pay/pay.py"
UPGRADE_FIX, PAY_FIX = "merged fix 6dc16e2 (#21)", "merged fix 00c5eea (#26)"
TRIES, CUSTOMERS = 3, 3  # as in demo/pay
# By the folder of the program: its work, what should happen, and the file that says so.
WORK = {
    "upgrade": ("A running nginx, with customers connected, is switched to quantum-safe encryption. The upgrade is killed on the way.",
                "Every open connection still answers, 8 new customers get the page, and a second upgrade finishes the work with nobody cut off.",
                MISSION),
    "pay": ("Three customers pay one after the other, each with up to three tries. Messages can get lost, and the payment service can be killed.",
            "Nobody pays twice, and nobody is told something about the payment that is not true.", "demo/pay/pay.py"),
    "vote": ("60 bits are each kept three times and read back by majority.", "Every bit is read back right.", "demo/vote/program.sh"),
    "nvidia": ("NVIDIA's decoder corrects two shots, one after the other, with clear_corrections() in between.",
               "The second shot is corrected as by a decoder that saw nothing before it.", "demo/nvidia/two_shots.py"),
    "chip": ("One recorded result of Google's chip goes through NVIDIA's decoding server.",
             "The decoder's answer is what the recording says happened.", "chip/world.py"),
}


class NoReport(Exception):
    """There is no failed future to report, or its record does not fit its program."""


def say(kind: str, text: str, source: str) -> dict:
    """One statement."""
    return {"kind": kind, "text": text, "from": source}


@dataclass(frozen=True)
class Case:
    """One failed future, and the records that the report is made from."""

    run: Path
    about: dict
    program: Program
    entries: dict[str, dict]
    entry: dict
    steps: list[str]
    looked: dict[str, str] | None  # what its machine answered after the run, by question
    other: dict  # the same future in the fixed version, from _in_fixed

    @property
    def path(self) -> list[dict]:
        return _path(self.entries, self.entry)


def _path(entries: dict[str, dict], entry: dict) -> list[dict]:
    """The futures on the way to this one, each with its question and answer."""
    path = []
    while entry["parent"] is not None:
        path.append(entry)
        entry = entries[entry["parent"]]
    return path[::-1]


def _fixed_run(run: Path, program: str | None) -> Path | None:
    """The newest finished run of the last version of the same program."""
    family = next((family for family in VERSIONS if program in family[:-1]), None)
    found = []
    for path in run.parent.glob("*/about.json") if family else ():
        about = json.loads(path.read_text())
        if about.get("program") == family[-1] and about.get("failed_to_run") is False:
            found.append((about["began"], path.parent))
    return max(found)[1] if found else None


def _in_fixed(run: Path, program: str | None, future: str) -> dict[str, object]:
    """What became of this future in the fixed version. `match` is its kind in app.compare, or None."""
    other = _fixed_run(run, program)
    nothing = {"match": None, "run": other and other.name, "future": None, "failed_in_all": None}
    if other is None:
        return nothing | {"said": say(CALCULATED, "No run of a later version of this program is here to compare with.", "app/programs.py")}
    try:
        found = compare(run, other)
    except (NotComparable, KeyError, ValueError) as error:
        return nothing | {"said": say(CALCULATED, f"The two runs cannot be compared: {error}.", "app.compare")}
    row = next(row for row in found["rows"] if row["before"] and row["before"]["world"] == future)
    after = row["after"]
    if after is None:
        text = f"The fixed version has no such future. {found['why_gone']}".strip()
    else:
        text = f"The same future {'passed' if after['state'] == 'passed' else 'gave: ' + after['state']} in {other.name}, as {after['world']}: {after['note']}."
    return nothing | {"match": row["kind"], "future": after and after["world"], "failed_in_all": found["after"]["failed"],
                      "said": say(CALCULATED if after is None else OBSERVED, text, f"app.compare of {run.name} and {other.name}")}


def _errors(answer: str) -> set[str]:
    return set() if answer == "none" else set(answer.split(","))


def _nearest(case: Case) -> dict[str, object]:
    """The passed future that is most like this one, and the first difference between the two."""
    passed = [entry for entry in case.entries.values() if entry.get("verdict") == "passed" and entry["parent"]]
    if not passed:
        return {"future": None, "said": [say(OBSERVED, "No future of this run passed.", "run.db")]}
    choose = _by_step if case.steps else _by_answers
    entry, how, difference = choose(case, passed)
    return {"future": entry["id"], "said": [
        say(CALCULATED, f"Chosen by this rule: {how}", "app/incident.py"), say(CALCULATED, difference, "run.db"),
        say(OBSERVED, f"It passed{': ' + entry['note'] if entry['note'] else ''}.", "run.db")]}


def _by_step(case: Case, passed: list[dict]) -> tuple[dict, str, str]:
    here = int(case.entry["answer"])
    found = min(passed, key=lambda one: (one["answer"] == "0", abs(int(one["answer"]) - here), int(one["answer"])))
    there = int(found["answer"])
    what = f"killed before step {there}, {case.steps[there - 1]}" if there else "not killed"
    return (found, "the passed future that was killed the fewest steps away, the earlier one when two are as near.",
            f"There the upgrade was {what}. Here it was killed before step {here}.")


def _by_answers(case: Case, passed: list[dict]) -> tuple[dict, str, str]:
    here = case.path

    def split_at(one: dict) -> tuple[int, dict, dict]:
        pairs = enumerate(zip(here, _path(case.entries, one)))
        return next((at, mine, other) for at, (mine, other) in pairs if mine["answer"] != other["answer"])

    def far(one: dict) -> tuple:
        at, mine, other = split_at(one)
        # The numbers of recorded results are only names, so none is nearer.
        errors = 0 if case.about.get("program") == "chip" else len(_errors(mine["answer"]) ^ _errors(other["answer"]))
        return -at, errors, -Fraction(one["chance"]["path"])

    found = min(passed, key=far)
    at, mine, other = split_at(found)
    asked = (mine["question"] or {}).get("model") or (mine["question"] or {}).get("kind")
    how = ("the likeliest passed future, because recorded results have no order." if case.about.get("program") == "chip" else
           "the passed future with the longest same beginning, then the fewest other errors, then the likeliest.")
    return found, how, (f"The first difference is at question {at + 1}, {asked}:"
                        f" the answer was {mine['answer']} here and {other['answer']} there.")


def _plain(case: Case) -> dict[str, object]:
    """What can be said of any failed future. The functions in TELLS replace parts of it."""
    note = case.entry["note"]
    return {
        "observed": [say(OBSERVED, f"The program gave the verdict \"failed\"{': ' + note if note else ', without a note'}.", "run.db")],
        "last_step_done": say(OBSERVED, "The program went on until it gave its verdict.", "run.db"),
        "killed_before": say(CALCULATED, "Nothing is killed in this mission.", "app/programs.py"),
        "first_disagreement": say(OBSERVED, note or "Only the verdict is recorded.", "run.db"),
        "second_try": [], "cause": [], "not_known": [],
        "repeat": {"command": None, "gives": None, "needs": []}}


def _held(steps: list[str], number: int) -> str | None:
    """Which process the upgrade holds just before step `number`."""
    held = None
    for step in steps[:number - 1]:
        if step.startswith("take hold of "):
            held = step.removeprefix("take hold of ")
        elif step.startswith("let go of "):
            held = None
    return held


def _upgrade(case: Case) -> dict[str, object]:
    """The upgrade that was killed. Its note says before which step, and what was wrong after that."""
    number, steps, note = int(case.entry["answer"]), case.steps, case.entry["note"]
    start = f"killed before step {number}, {(steps[number - 1:] or ['not listed'])[0]}: " if number else "not killed: "
    if not note.startswith(start):
        raise NoReport(f"the note does not fit the list of steps: {note}")
    problem, _, counted = note.removeprefix(start).partition(" (old connections: ")  # notes of older runs have no counts
    gone = re.search(r'the upgrade cannot be run again: .*"no process (\d+)"', problem)
    return {"observed": [say(OBSERVED, f"The mission noted: {problem}.", "run.db"), *_served(problem),
                         *([say(OBSERVED, f"Counted: old connections: {counted.removesuffix(')')}.", "run.db")] if counted else [])],
            "last_step_done": _last(number, steps),
            "killed_before": say(OBSERVED, f"Step {number} of {len(steps)}: {steps[number - 1]}." if number else "The upgrade was not killed.", "run.db and steps.json"),
            "first_disagreement": say(OBSERVED, problem.partition("; ")[0] + ".", "run.db"),
            "process_state": _main_process(case, gone[1]) if gone else [],
            "second_try": _second_upgrade(problem), "cause": _why_upgrade(case, number, bool(gone)),
            "not_known": _unknown_upgrade(case, bool(gone)), "repeat": _again_upgrade(case, number)}


def _last(number: int, steps: list[str]) -> dict:
    if number == 1:
        return say(CALCULATED, "No step was done.", "steps.json")
    text = f"Step {number - 1}: {steps[number - 2]}." if number else f"All {len(steps)} steps."
    return say(CALCULATED, text, "steps.json. The mission gives no verdict when the steps before the kill are others")


def _served(problem: str) -> list[dict]:
    """The checks that must have passed, worked out from the fixed order in which the mission checks."""
    if problem.startswith(("the upgrade cannot", "still not", "a quantum-safe", "after a second")):
        return [say(CALCULATED, "After the kill, every old connection still answered and all 8 new customers got the page:"
                    " the mission runs the upgrade again only when nobody is cut off.", MISSION)]
    if "new customers" not in problem:
        return [say(CALCULATED, "All 8 new customers got the page: the mission would have noted it otherwise.", MISSION)]
    return []


def _main_process(case: Case, process: str) -> list[dict]:
    return [say(OBSERVED, f"The second upgrade found no process {process}.", "run.db"),
            say(CALCULATED, f"Process {process} was nginx's main process: its number was read from nginx's own file before the upgrade."
                " So it was gone when the second upgrade began. Just before that, every customer was still served.", MISSION)]


def _second_upgrade(problem: str) -> list[dict]:
    if "the upgrade cannot be run again" in problem:
        return [say(OBSERVED, "A second upgrade was started, and it was refused.", "run.db")]
    if problem.startswith(("still not", "a quantum-safe", "after a second")):
        return [say(OBSERVED, f"A second upgrade ended, and then: {problem}.", "run.db")]
    return [say(CALCULATED, "No second upgrade was tried: the mission stops when a customer is cut off.", MISSION)]


def _why_upgrade(case: Case, number: int, gone: bool) -> list[dict]:
    """The cause is confirmed only when this step passes or is gone after the fix, and no future fails there."""
    held, match = _held(case.steps, number), case.other["match"]
    if not held:
        return []
    who = "Nginx's main process" if held == "master" else f"{held.capitalize()} of nginx"
    found = [say(CALCULATED, f"{who} was held by the upgrade when that was killed.", "steps.json")]
    if case.about.get("program") != "upgrade-before" or match not in ("fixed", "gone") or case.other["failed_in_all"]:
        return [*found, say(SUSPECTED, f"{who} was left in the middle of a call that the upgrade made in it.", "steps.json")]
    proof = "the same step passes" if match == "fixed" else "it takes this step out, and no future fails"
    return [*found, say(CONFIRMED, "The older shield called into nginx step by step. Killed in between, it left nginx halfway.",
                        f"{UPGRADE_FIX}: {proof} in {case.other['run']}"),
            say(SUSPECTED, f"{who} then crashed{'' if gone else ', and its connections ended with it'}. The text of the fix says"
                " that nginx crashed. This run holds no signal and no log of it.", f"{UPGRADE_FIX} and run.db")]


def _unknown_upgrade(case: Case, gone: bool) -> list[dict]:
    found = [say(OBSERVED, "No log of nginx and no signal is recorded, so the records do not say how or exactly when a process of it ended.", case.run.name),
             say(CALCULATED, "How likely this is in real life. Every step got the same share, and the steps do not last equally long.", "demo/upgrade/model.py")]
    if gone and case.looked is None:
        found.append(say(OBSERVED, "Which processes of nginx were left, and whether customers were still served later.", "inside.json"))
    if case.other["match"] == "gone":
        found.append(say(CALCULATED, "Whether the fixed version would pass at this step: it does not have it.", "app.compare"))
    return found


def _again_upgrade(case: Case, number: int) -> dict[str, object]:
    steps = case.run / "steps.json"
    file = steps.relative_to(ROOT) if steps.is_relative_to(ROOT) else steps
    how = case.program.argument
    needs = ["x86-64 Linux, as root. It cannot run on a Mac: it follows the upgrade with ptrace.",
             "A fresh nginx, set up and started as in demo/upgrade/setup.sh, with nothing in /var/lib/qshield.",
             "The shield in shield/build, made by scripts/build-shield.sh."]
    if how == "before":
        needs.append("The older shield in shield/build-before, made as in .github/workflows/split.yml.")
    needs += ["If the upgrade takes other steps on that computer, the command stops without a verdict.",
              "The number of the process, and how many connections are cut off, can be others there."]
    return {"command": f"python3 -B {MISSION} given /run/nginx.pid {shlex.quote(str(file))} {number} {how}",
            "gives": json.dumps([False, case.entry["note"]]), "needs": [say(OBSERVED, need, "the files that it names") for need in needs]}


@dataclass(frozen=True)
class Try:
    """One try of one customer to pay."""

    order: int
    number: int
    fault: str | None

    @property
    def taken(self) -> bool:
        return self.fault != "request_lost"


def _tries(path: list[dict]) -> list[Try]:
    """What happened at each try. The shop asks in a fixed order, and a fault ends the try."""
    left = [(one["question"].get("model"), one["answer"]) for one in path]
    found, order, number = [], 1, 1
    while order <= CUSTOMERS:
        fault = None
        for model in ("request_lost", "killed", "answer_lost"):
            if not left or left[0][0] != model:
                raise NoReport("the questions of this future are not those of the payment")
            if left.pop(0)[1] != "none":
                fault = model
                break
        found.append(Try(order, number, fault))
        order, number = (order, number + 1) if fault and number < TRIES else (order + 1, 1)
    if left:
        raise NoReport("this future has more questions than the payment asks")
    return found


def _pay(case: Case) -> dict[str, object]:
    """The payment. Its answers say what went wrong at each try, and the note names the order."""
    tries, note = _tries(case.path), case.entry["note"]
    order = int(re.match(r"order (\d+) ", note)[1])
    mine = [one for one in tries if one.order == order]
    faults = [say(CALCULATED, f"Order {one.order}, try {one.number}. {case.program.events[one.fault]}.", f"run.db and {SHOP}")
              for one in tries if one.fault]
    killed = [one for one in mine if one.fault == "killed"] or [one for one in tries if one.fault == "killed"]
    where = f"order {killed[0].order}, try {killed[0].number}" if killed else ""
    return {"observed": [say(OBSERVED, f"The program noted: {note}.", "run.db"), *faults],
            "last_step_done": say(CALCULATED, f"The service took the money, in {where}." if killed else "Every step was done: no service was killed.", SHOP),
            "killed_before": say(CALCULATED, f"The service was killed before it could answer, in {where}." if killed else "Nothing was killed in this future.", SHOP),
            "first_disagreement": _first_wrong(mine, note), "process_state": [],
            "second_try": [_after(one) for one in mine[1:]], "cause": _why_pay(case, note),
            "not_known": [say(OBSERVED, "How likely this is in a real shop: the chances of these faults are assumed.", "demo/pay/models.py")],
            "repeat": _again_pay(case)}


def _first_wrong(mine: list[Try], note: str) -> dict:
    """The first try after which something is not true. NoReport when the answers do not explain the note."""
    taken, order = [one for one in mine if one.taken], mine[0].order
    paid = re.match(rf"order {order} was paid (\d+) times", note)
    if not taken or paid and int(paid[1]) != len(taken):
        raise NoReport("the answers of this future do not explain its note")
    if not paid:
        text = f"After try {mine[-1].number} the customer of order {order} was told \"failed\", but try {taken[0].number} had taken the money."
    else:
        text = f"Order {order}, try {taken[1].number}: the shop took the money a second time. Try {taken[0].number} had taken it."
    return say(CALCULATED, text, f"run.db and {SHOP}")


def _after(one: Try) -> dict:
    ended = {None: "reached the shop and was answered \"paid\"", "request_lost": "was lost on the way", "killed": "reached the shop, and the service was killed",
             "answer_lost": "reached the shop, and its answer was lost"}[one.fault]
    return say(CALCULATED, f"Try {one.number} of order {one.order} {ended}.", f"run.db and {SHOP}")


def _why_pay(case: Case, note: str) -> list[dict]:
    causes = []
    if re.search(r"was paid \d+ times", note):
        causes.append("The shop takes money for every request. It does not look whether the order was paid, so a second try pays again.")
    if "was told that it failed" in note:
        causes.append("A customer without an answer is told \"failed\", although nobody knows whether the money was taken.")
    if case.other["match"] == "fixed":
        return [say(CONFIRMED, text, f"{PAY_FIX}: the same future passes in {case.other['run']}") for text in causes]
    return [say(SUSPECTED, text, SHOP) for text in causes]


def _played(answers: list[str], command: str) -> str:
    """A shell command that gives a program the answers of this future, one line for each question."""
    lines = (json.dumps({"errors": [] if answer == "none" else [int(one) for one in answer.split(",")]}) for answer in answers)
    return f"printf '%s\\n' {' '.join(map(shlex.quote, lines))} | {command}"


def _verdict(case: Case) -> str:
    return json.dumps({"cmd": "VERDICT", "result": "fail", "note": case.entry["note"]})


def _again_pay(case: Case) -> dict[str, object]:
    command = f"PYTHONPATH=demo/played python3 -B demo/pay/pay.py {case.program.argument} \"$(mktemp -d)\""
    return {"command": _played([one["answer"] for one in case.path], command), "gives": _verdict(case),
            "needs": [say(OBSERVED, "Python 3.11, on a Mac or on Linux. No Virtax: the recorded answers are played to the real shop.", "demo/played/qpu.py")]}


def _vote(case: Case) -> dict[str, object]:
    flipped = sorted(map(int, _errors(case.entry["answer"])))
    wrong = [bit for bit in sorted({copy // 3 for copy in flipped}) if sum(copy // 3 == bit for copy in flipped) > 1]
    if not wrong or case.entry["note"] != f"bit {wrong[-1]}":
        raise NoReport("the flipped copies do not explain the note")
    copies = " and ".join(str(copy) for copy in flipped if copy // 3 == wrong[0])
    return {"first_disagreement": say(CALCULATED, f"Bit {wrong[0]} was read back wrong.", "run.db and demo/vote/program.sh"),
            "cause": [say(CALCULATED, f"Copies {copies} both flipped. Both belong to bit {wrong[0]}, so its majority was wrong.", "run.db and demo/vote/program.sh")],
            "not_known": [say(OBSERVED, "How often real memory does this: the errors come from a model.", "demo/vote/models.py")],
            "repeat": _whole_mission(case)}


def _nvidia(case: Case) -> dict[str, object]:
    command = "PYTHONPATH=repro/cudaq-qec-1010 python3 demo/nvidia/two_shots.py clear_corrections"
    return {"cause": [say(SUSPECTED, "What was left of the first shot changed the correction of the second. With reset_decoder() no future failed,"
                          " but that run is not matched to this one future by future, and no fix of it is tested here.",
                          "results/cudaq-qec-1010-virtax.json and NVIDIA's issue 1010")],
            "not_known": [say(OBSERVED, "What a real device would do: the errors come from a model.", "demo/nvidia/two_shots.py")],
            "repeat": {"command": _played([case.entry["answer"]], command), "gives": _verdict(case),
                       "needs": [say(OBSERVED, "x86-64 Linux with cudaq-qec 0.9.1, installed as in repro/cudaq-qec-1010/README.md. No Virtax.",
                                     "repro/cudaq-qec-1010/README.md")]}}


def _chip(case: Case) -> dict[str, object]:
    return {"not_known": [say(OBSERVED, "Why the decoder was wrong here. A decoder gives the likelier explanation, and that is not always what happened.", "chip/README.md")],
            "repeat": {"command": "scripts/test-chip.sh PATH_TO_QPU_KO RECORDING 4", "gives": None, "needs": [
                say(OBSERVED, "x86-64 Linux with Virtax, and Google's recording. It runs the whole mission again, not this future alone.", "scripts/test-chip.sh")]}}


def _whole_mission(case: Case) -> dict[str, object]:
    words = [case.program.folder, case.program.argument, case.about.get("worlds"), case.about.get("parallel")]
    return {"command": "scripts/run-program.sh PATH_TO_QPU_KO FOLDER " + " ".join(shlex.quote(str(word)) for word in words), "gives": None,
            "needs": [say(OBSERVED, "x86-64 Linux with Virtax. It runs the whole mission again, not this future alone.", "scripts/run-program.sh")]}


TELLS = {"upgrade": _upgrade, "pay": _pay, "vote": _vote, "nvidia": _nvidia, "chip": _chip, "teleport": lambda case: {"repeat": _whole_mission(case)}}


def _inside(case: Case) -> list[dict]:
    if case.looked is None:
        return [say(OBSERVED, "Nobody looked into this machine, so what was left in it is not recorded.", "inside.json")]
    return [say(OBSERVED, f"Asked after the run: {title} {' / '.join(line.strip() for line in answer.strip().splitlines())}", "inside.json")
            for title, answer in case.looked.items()]


def _runs(case: Case) -> list[dict]:
    tries, verdicts = case.entry["tries"], case.entry["verdicts"]
    found = [say(OBSERVED, f"The engine started this future {tries} times: a machine was lost before it gave a verdict.", "run.db")] if tries > (verdicts or 1) else []
    text = "Whether this future was repeated: this ledger does not note it." if verdicts is None else "This future gave one verdict. It was not repeated in this run." if verdicts == 1 else f"This future was run {verdicts} times, and failed each time."
    again = case.run.parent == published.RECORDED and published.again(case.run.name).get(case.entry["id"].partition(":")[2])
    later = f"It ran again on plain Linux, without Virtax: {again['failed']:,} times it failed, {again['passed']:,} times it passed." if again else ""
    return [*found, say(OBSERVED, text, "run.db"), *([say(OBSERVED, later, "results/upgrade-repeated-before.jsonl and measures-again.jsonl.gz")] if again else [])]


def _case(run: Path, future: str | None) -> Case:
    """Reads the run, and chooses the likeliest failed future when none is named."""
    found = trace(run)
    entries = {entry["id"]: entry for entry in found["entries"]}
    failed = [entry for entry in entries.values() if entry.get("verdict") == "failed"]
    entry = entries.get(future) if future else max(failed, key=lambda one: Fraction(one["chance"]["path"]), default=None)
    if entry is None:
        raise NoReport(f"there is no future {future} in {run.name}" if future else f"no future of {run.name} failed")
    if entry not in failed:
        raise NoReport(f"{future} did not fail: it is {entry['state']}")
    about, steps, looked = (json.loads((run / name).read_text()) if (run / name).exists() else None
                            for name in ("about.json", "steps.json", "inside.json"))
    return Case(run, about, PROGRAMS.get(found["program"], Program("", "", "")), entries, entry, steps or [],
                (looked or {}).get(entry["id"]), _in_fixed(run, found["program"], entry["id"]))


def report(run: Path, future: str | None = None) -> dict[str, object]:
    """All that the records tell about one failed future. NoReport when there is none, or it does not fit."""
    case = _case(run, future)
    work, expected, source = WORK.get(case.program.folder, (case.about.get("question", ""), "The program gives the verdict \"passed\".", "about.json"))
    tells = TELLS.get(case.program.folder) if case.path else None  # without a question, only the verdict is known
    told = _plain(case) | (tells(case) if tells else {})
    unknown, entry, other = list(told["not_known"]), case.entry, case.other
    if case.about.get("failed_to_run") is not False:
        unknown.append(say(OBSERVED, "Whether the record is right: the run did not end well, or the checker did not agree.", "about.json"))
    if not told["cause"]:
        unknown.append(say(OBSERVED, "The cause. Nothing that is recorded shows it.", run.name))
    return {"run": run.name, "title": case.about.get("title"), "program": case.about.get("program"), "future": entry["id"],
            "parent": entry["parent"], "chance": entry["chance"], "server": entry["server"],
            "work": say(OBSERVED, work, source), "expected": say(OBSERVED, expected, source),
            **{name: told[name] for name in ("observed", "last_step_done", "killed_before", "first_disagreement")},
            "process_state": [*told.get("process_state", []), *_inside(case)],
            "second_try": [*told["second_try"], *_runs(case)], "nearest_passed": _nearest(case),
            "fixed_version": {"run": other["run"], "future": other["future"], "match": other["match"], "said": other["said"]},
            "cause": told["cause"], "repeat": told["repeat"], "not_known": unknown}


TITLES = (("work", "The work"), ("expected", "What should happen"), ("observed", "What happened"), ("last_step_done", "Last step done"),
          ("killed_before", "Killed before"), ("first_disagreement", "First thing that is wrong"), ("process_state", "The processes"),
          ("second_try", "The second try"), ("nearest_passed", "The nearest future that passed"), ("fixed_version", "The same future after the fix"),
          ("cause", "Cause"), ("repeat", "To repeat it"), ("not_known", "Not known"))


def text(found: dict) -> str:
    """The report for a person, without where each statement comes from."""
    lines = [f"{found['title']}: future {found['future']} of {found['run']} failed",
             f"It comes from {found['parent'] or 'no other future'}. Its chance in this run is {found['chance']['about']:.3g}."]
    for key, title in TITLES:
        part = found[key]
        said = part if isinstance(part, list) else [part] if "kind" in part else part.get("said", part.get("needs"))
        name = f" {part['future']}" if key in ("nearest_passed", "fixed_version") and part["future"] else ""
        lines += ["", f"{title}{name}"]
        if key == "repeat":
            lines += [f"  {part['command'] or 'No command does it.'}"] + [f"  It gave: {part['gives']}"] * bool(part["gives"])
        said = said if isinstance(said, list) else [said]
        lines += [f"  [{one['kind']}] {one['text']}" for one in said] or ["  Not known."]
    return "\n".join(lines)


def main(run: str, future: str | None, plain: bool) -> int:
    try:
        found = report(folder(run), future)
    except (NoReport, OSError, sqlite3.Error, KeyError, ValueError) as error:
        print(f"no report: {error}", file=sys.stderr)
        return 2
    print(text(found) if plain else json.dumps(found, indent=2))
    return 0


if __name__ == "__main__":
    WORDS = [word for word in sys.argv[1:] if word != "--text"]
    if len(WORDS) not in (1, 2) or any(word.startswith("-") for word in WORDS):
        sys.exit(__doc__)
    sys.exit(main(WORDS[0], WORDS[1] if len(WORDS) == 2 else None, "--text" in sys.argv))
