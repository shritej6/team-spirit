"""Many live upgrades under load. Each one is a fresh nginx that has never
seen the agent. usage: thousand.py COUNT OUTPUT.jsonl [PARALLEL]

One raw line for each upgrade, then a summary. Any lost connection, wrong byte
or wrong key exchange makes the run fail, and stays in the output.
"""
import json
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import Load, Nginx  # noqa: E402
from probe import NEW  # noqa: E402


def upgrade(number):
    """Upgrade and undo one server. Returns its raw record."""
    record, server = {"upgrade": number, "problems": []}, Nginx()
    try:
        workers, load = server.workers(), Load(server, old=20, churn=1)
        for command, state in (("apply", "new"), ("undo", "old")):
            _, reply = server.shield(command)
            record[command] = reply
            if reply.get("state") != state:
                record["problems"].append(f"{command}: {reply}")
            time.sleep(0.1)
        record["load"] = got = load.stop()
        if got["error_count"]:
            record["problems"].append("lost connection or wrong bytes")
        if not got["new"].get(f"modern {NEW}"):
            record["problems"].append("no client got the new key exchange")
        if got["old_connections"] != 20 or got["old_answers_min"] < 3:
            record["problems"].append("an old connection was not used")
        if server.workers() != workers:
            record["problems"].append(f"workers changed from {workers}: {server.log()}")
    except Exception as error:            # a crash of the test is a failure too
        record["problems"].append(repr(error))
    finally:
        server.close()
    return record


def code_id():
    """Git's id of the shield folder. Unlike a commit id, it depends on the files only."""
    if "SHIELD_CODE" in os.environ:       # given from outside, where there is no git
        return os.environ["SHIELD_CODE"]

    def git(*words):
        return subprocess.run(["git", *words], capture_output=True, text=True,
                              cwd=Path(__file__).parents[1]).stdout.strip()
    return git("rev-parse", "HEAD:shield") + (" with changes" if git("status", "--porcelain", ".") else "")


def summary(records, seconds):
    """The totals of all upgrades, where they ran, and which code was tested."""
    paused = sorted(p for r in records for p in r.get("apply", {}).get("paused_us", []))
    loads = [r["load"] for r in records if "load" in r]
    new = {}
    for load in loads:
        for kind, count in load["new"].items():
            new[kind] = new.get(kind, 0) + count
    return {
        "summary": True, "upgrades": len(records),
        "failed": sum(bool(r["problems"]) for r in records),
        "old_connections": sum(x["old_connections"] for x in loads),
        "answers_on_old_connections": sum(x["old_answers"] for x in loads),
        "new_connections": new, "errors": sum(x["error_count"] for x in loads),
        "pause_us": {"median": paused[len(paused) // 2], "p99": paused[len(paused) * 99 // 100],
                     "max": paused[-1]} if paused else None,
        "seconds": round(seconds, 1), "finished": datetime.now(timezone.utc).isoformat("T", "seconds"),
        "where": f"nested, {platform.machine()}, Linux {platform.release()}, "
                 + ("in" if os.environ.get("IN_VIRTAX") else "not in") + " a Virtax machine",
        "code": code_id()}


def main():
    count, output = int(sys.argv[1]), Path(sys.argv[2])
    begin, records = time.monotonic(), []
    output.parent.mkdir(exist_ok=True)
    with output.open("w") as out, ThreadPoolExecutor(int((sys.argv + ["2"])[3])) as pool:
        for record in pool.map(upgrade, range(1, count + 1)):
            records.append(record)
            print(json.dumps(record), file=out, flush=True)
        total = summary(records, time.monotonic() - begin)
        print(json.dumps(total), file=out)
    print(json.dumps(total, indent=1))
    return 1 if total["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
