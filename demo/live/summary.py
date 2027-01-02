"""Checks what scripts/test-live.sh left, and makes one table of it.

usage: summary.py check FOLDER             was the live machine treated right?
       summary.py join FOLDER... TARGET    all states in TARGET.json and TARGET.jsonl
       summary.py table FILE               the table for people
A difference between the two ways is a result. It is never an error here.
"""
import json
import sys
from pathlib import Path

ORDER = ["just-started", "openssl-updated", "libc-updated", "nginx-updated", "config-changed",
         "config-unfinished", "worker-draining", "long-use",
         "older-43", "older-50", "older-60", "older-91", "older-94"]


def problems(report):
    """What is wrong in one report, in words. These things must hold whatever the copies found."""
    if "error" in report:
        return [report["error"]]
    live, planted = report["live"], report["planted"]
    refused = bool(live["why_not"])
    rules = [(refused or live["upgraded"] or live["applied"].get("state") != "new",
              "the shield said that the live machine is upgraded, but it is not"),
             (not refused or live["applied"] is None, "the upgrade was applied although a rule said no"),
             (not refused or planted or live["untouched"], "the live machine was changed without a yes"),
             (planted or not live["customers_wrong"],
              f"customers of the live machine: {live['customers_wrong']}"),
             (report["how"] == "now" or live["test"]["failed"], "the planted bad upgrade was not found"),
             (not planted or any("not as it was" in why for why in live["why_not"]),
              "the planted change of the live machine was not seen"),
             (planted != "worker" or live["customers_wrong"], "customers were cut off, and nobody saw it"),
             ("look" not in report.get("fresh", {}) or report["fresh"]["look"]["kernel"] != live["look"]["kernel"],
              "the fresh start was a copy of the live machine")]
    return [wrong for good, wrong in rules if not good]


def read(folders):
    """The reports of single states. A joined file is a list: it is not read again."""
    every = [(path, json.loads(path.read_text())) for folder in folders
             for path in sorted(Path(folder).rglob("*.json"))]
    return [(path, one) for path, one in every if isinstance(one, dict) and one.get("format") == "live 1"]


def check(folder):
    """Prints what is wrong in all reports. Returns True, exit code 1, if something is, or if
    there is no report."""
    reports = read([folder])
    found = [f"{path.stem}: {wrong}" for path, report in reports for wrong in problems(report)]
    if not reports:
        found = [f"there is no report in {folder}"]
    print("\n".join(found) or "PASS: the live machine was changed only after every copy passed")
    return bool(found)


def futures(path, report):
    """Every record of the engine, with the state and the way in front."""
    for way in ("live", "fresh"):
        worlds = path.with_name(f"{report['state']}-{way}.worlds")
        for line in worlds.read_text().splitlines() if worlds.exists() else []:
            yield {"state": report["state"], "how": report["how"], "planted": report["planted"],
                   "way": way, "record": json.loads(line)}


def join(*words):
    """Writes all reports to one file and all futures to another. Returns True, exit code 1,
    if a report is wrong."""
    *folders, target = words
    reports = read(folders)
    reports.sort(key=lambda one: (ORDER.index(one[1]["state"]), one[1]["how"] != "now", one[1]["planted"] or ""))
    Path(f"{target}.json").write_text(json.dumps([report for _, report in reports], indent=1) + "\n")
    with open(f"{target}.jsonl", "w", encoding="utf-8") as file:
        for path, report in reports:
            file.writelines(json.dumps(one) + "\n" for one in futures(path, report))
    return any(problems(report) for _, report in reports)


def counted(side):
    """How many copies of one way passed, in words, and why the others failed."""
    if side.get("starts") is False:
        return "nginx does not start"
    test = side["test"]
    why = ", ".join(f"{count} {name}" for name, count in test["reasons"].items())
    return f"{test['passed']} of {test['futures']} passed" + (f" ({why})" if why else "")


def table(file):
    """Prints one row for each report. Waits are in milliseconds."""
    print("| State of the live server | Copies of it | Fresh start from its disk | Same? | The live server | "
          "Longest wait outside: before, at the save, while the copies ran |")
    print("|---|---|---|---|---|---|")
    for report in json.loads(Path(file).read_text()):
        if "error" in report:
            print(f"| {report['state']} | {report['error'][:80]} | | | | |")
            continue
        live, seen = report["live"], report["live"]["outside"]["seen"]
        waits = ", ".join(f"{seen[name]['longest_ms']:g}" for name in ("before", "saved", "copies run"))
        fate = {(True, True): "was upgraded already", (True, False): "upgraded", (False, True): "untouched",
                (False, False): "not upgraded, changed by the plant"}[live["upgraded"], live["untouched"]]
        same = {True: "yes", False: "**no**", None: ""}[report.get("same")]
        name = " + ".join(filter(None, [report["state"], report["how"].replace("now", ""), report["planted"]]))
        fresh = counted(report["fresh"]) if "fresh" in report else ""
        print(f"| {name} | {counted(live)} | {fresh} | {same} | {fate} | {waits} ms |")
    return False


if __name__ == "__main__":
    sys.exit({"check": check, "join": join, "table": table}[sys.argv[1]](*sys.argv[2:]))
