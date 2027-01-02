"""Prints the numbers that we publish, out of the records of whole runs, so that nobody types one.

usage: numbers_out.py BUILD RUN...     RUN is the number of a run of .github/workflows/change.yml

It fetches every folder of each run and refuses a run with a missing one, a trial without a
verdict, a trial that was helped and a trial on another build than BUILD. Prints JSON:
{"NAME": {"value": TEXT, "run": URL or a list of them}}. A value is text, as the template takes 0 for a gap.

KILLS, SERVER_LOSSES      faults that really took place, in all trials
MIXES, SERVER_MIXES       trials where the judge saw two versions (R2) or an old answer after a new one
                          (R3), of all trials and of those that lost a server. Trials in which it
                          could not tell are added in words: "0 (3 not known)"
MEMORY_LOST               trials that promise the memory, in which a machine started without it or was
                          not heard at the end (memory.py)
HUNG                      changes that Virtax had not ended within the told time
WORKER_KILLS_BEFORE_DECISION, CANCELLED_BY_WORKER    of the trials that ask for a commit: the worker
                          was killed before the decision, and how many of these changes were cancelled
LOST, WAIT_NO_KILL, WAIT_MAX    requests without an answer, and the longest wait since the begin in
                          trials without a fault and in all. Waits are rounded up
STOCK_LOST, STOCK_WAIT    the same of the control, killed or not
PRICE_SCRIPT_*, PRICE_CHANGE_*    of the rounds in which nothing is hit: price.py explains them
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import memory
import price
import record
import waits

REPOSITORY = "shritej6/team-spirit"
MIX = {"R2", "R3"}


def read_folder(folder, build):
    """The trials of a folder with what the judge and the clients saw. `build` is None for the control."""
    each = {one["trial"]: one for one in json.loads((folder / "judge.json").read_text(encoding="utf-8"))["each"]} if build else {}
    trials = []
    for row in record.read(folder / "trials.jsonl"):
        name, cut_off = row["trial"], row["began_ns"] is None
        if build and name not in each:
            raise SystemExit(f"{name}: the judge has not seen it")
        if build and not cut_off and (row["build"] != build or row["helped"] != []):
            raise SystemExit(f"{name}: it ran on {row['build']} with the help {row['helped']}, so it does not count")
        lines = [] if cut_off else [one for one in record.read(folder / f"answers-{name}.jsonl.gz")
                                    if one["t1"] is None or one["t1"] >= row["began_ns"]]
        steps = "" if cut_off else (folder / f"steps-{name}.txt").read_text(encoding="utf-8")
        judged = each.get(name, {})
        wrong = {} if cut_off or not build else memory.look(folder, row)
        priced = folder.name.startswith("trials-price")
        if priced and cut_off:
            raise SystemExit(f"{name}: this round was cut off, so the price is not known")
        others = record.read(folder / f"others-{name}.jsonl.gz") if priced else []
        trials.append({"row": row, "price": (lines, others, row["began_ns"]) if priced else None, "lost": sum(not one["ok"] for one in lines),
                       "forgot": row.get("promise") == "memory" and (cut_off or any(wrong.values())),
                       "wait": max(((one["t1"] - one["t0"]) / 1e9 for one in lines if one["ok"]), default=0),
                       "early": not cut_off and waits.could_be_lost(row, steps),
                       "mix": bool(MIX & set(judged.get("broken", ()))), "no_idea": bool(MIX & set(judged.get("unknown", ())))})
    return trials


def mixes(trials):
    """How many are a mix. What the judge could not tell is said next to it."""
    unsure = sum(one["no_idea"] and not one["mix"] for one in trials)
    return f"{sum(one['mix'] for one in trials)}" + (f" ({unsure} not known)" if unsure else "")


def of_changes(trials):
    """The numbers of the trials with `vx change`."""
    servers = [one for one in trials if one["row"]["kind"] in record.SERVERS]
    early = [one for one in trials if one["early"] and one["row"]["kind"] == "worker"]
    quiet = [one["wait"] for one in trials if one["row"]["kind"] == "none" and one["wait"]]
    return {"KILLS": sum(one["row"]["kind"] in record.PROGRAMS for one in trials), "SERVER_LOSSES": len(servers),
            "MIXES": mixes(trials), "SERVER_MIXES": mixes(servers), "MEMORY_LOST": sum(one["forgot"] for one in trials), "HUNG": sum(one["row"]["ended"] is False for one in trials),
            "WORKER_KILLS_BEFORE_DECISION": len(early), "CANCELLED_BY_WORKER": sum(one["row"]["state"] == "aborted" for one in early),
            "LOST": sum(one["lost"] for one in trials), "WAIT_MAX": price.text(max(one["wait"] for one in trials)),
            **({"WAIT_NO_KILL": price.text(max(quiet))} if quiet else {})}


def numbers(folders, build):
    """All names, from pairs of the address of a run and one of its folders."""
    found = {}
    for stock in (False, True):
        mine = [(run, folder) for run, folder in folders if folder.name.startswith(("trials-stock", "trials-pricestock")) == stock]
        trials = [one for _, folder in mine for one in read_folder(folder, None if stock else build)]
        if not trials:
            continue
        runs = list(dict.fromkeys(run for run, _ in mine))
        values = of_changes(trials) if not stock else {
            "STOCK_LOST": sum(one["lost"] for one in trials), "STOCK_WAIT": price.text(max(one["wait"] for one in trials))}
        if rounds := [price.round_of(*one["price"]) for one in trials if one["price"]]:
            values |= price.names("SCRIPT" if stock else "CHANGE", rounds)
        found.update({name: {"value": str(value), "run": runs[0] if len(runs) == 1 else runs} for name, value in values.items()})
    return found


def whole_run(run, jobs, folders):
    """Refuses a run when a runner left no records: the trials that are missing may be the bad ones."""
    want = {"trials-" + job.rstrip(")").rsplit(", ", 1)[1] for job in jobs if job.startswith("trials (")}
    if not want or want != {folder.name for folder in folders}:
        raise SystemExit(f"run {run}: records of {sorted(want ^ {folder.name for folder in folders}) or 'every runner'} are missing")


def fetch(run, into):
    """Every folder of records of a run, with the address of the run."""
    def gh(*words):
        return subprocess.run(["gh", "run", *words, "-R", REPOSITORY], check=True, stdout=subprocess.PIPE, text=True).stdout
    about = json.loads(gh("view", run, "--json", "url,jobs,status"))
    if about["status"] != "completed":
        raise SystemExit(f"run {run} has not ended")
    gh("download", run, "--pattern", "trials-*", "--dir", str(into))
    folders = sorted(path for path in into.iterdir() if path.is_dir())
    whole_run(run, [job["name"] for job in about["jobs"]], folders)
    return [(about["url"], folder) for folder in folders]


def main(words):
    if len(words) < 2 or not all(run.isdigit() for run in words[1:]):
        sys.exit(__doc__[__doc__.index("usage:"):].split("\n\n")[0])
    with tempfile.TemporaryDirectory() as place:
        folders = []
        for run in dict.fromkeys(words[1:]):
            into = Path(place) / run
            into.mkdir()
            folders += fetch(run, into)
        print(json.dumps(numbers(folders, words[0]), indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
