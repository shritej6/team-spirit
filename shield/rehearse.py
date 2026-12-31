#!/usr/bin/env python3
"""Tries an upgrade plan on a copy of a live Virtax machine, and only then on
the machine itself.

usage: rehearse.py PLAN.json --machine ID [--dry-run]
The machine must hold this folder, with its build, in /opt/shield.
"""
import argparse
import json
import sys

import judge
from nginx import Refused
from plan import parse
from virtax import Machine

GUEST = "/opt/shield"


def _json(done, what):
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Refused(f"{what} gave no answer: {done.stderr.strip()[-300:]}") from None


def master(machine, pid_file):
    text = machine.run("cat", pid_file).stdout.strip()
    if not text.isascii() or not text.isdigit():
        raise Refused(f"no process number in {pid_file}")
    return text


def rehearse(machine, plan, pid_file="/run/nginx.pid"):
    """(facts, reasons to refuse). The real machine is copied, never changed."""
    pid = master(machine, pid_file)
    with machine.copy() as copy:
        done = copy.run("python3", f"{GUEST}/trial.py", pid, ":".join(plan["groups"]))
        facts = _json(done, "the rehearsal")
    return facts, judge.problems(facts, plan)


def carry_out(machine, text, dry_run=False, pid_file="/run/nginx.pid"):
    """Check, rehearse, judge, apply. Returns a report; `applied` says how it ended."""
    report = {"applied": False, "rehearsed": False}
    try:
        plan = parse(text)
        report["facts"], report["refused"] = rehearse(machine, plan, pid_file)
        report["rehearsed"] = True
        if report["refused"] or dry_run:
            return report
        done = machine.run("python3", f"{GUEST}/shield.py", "apply", "--pid",
                           master(machine, pid_file), "--groups", ":".join(plan["groups"]))
        report["reply"] = _json(done, "the shield")
        report["applied"] = report["reply"].get("state") == "new"
        if not report["applied"]:
            report["refused"] = [report["reply"].get("error", "unknown reply")]
    except Refused as error:
        report["refused"] = [str(error)]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("plan", help="file with the plan, - for standard input")
    parser.add_argument("--machine", required=True)
    parser.add_argument("--pid-file", default="/run/nginx.pid")
    parser.add_argument("--dry-run", action="store_true", help="stop after the rehearsal")
    args = parser.parse_args()
    with (sys.stdin if args.plan == "-" else open(args.plan)) as f:
        report = carry_out(Machine(args.machine), f.read(), args.dry_run, args.pid_file)
    print(json.dumps(report, indent=1))
    return 0 if report["applied"] or (args.dry_run and not report["refused"]) else 1


if __name__ == "__main__":
    sys.exit(main())
