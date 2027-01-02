"""The other tests of the project, for the window "What is this?" of the page: what each one asked,
what came out, and the document that explains it.

The recorded runs are the picture of the page. These tests have no picture there, and some of
them are newer. Each number is read from the published results, so the page cannot say another
one. A result that no longer fits its sentence is a ValueError, and then no page is made."""

from __future__ import annotations

import json
from functools import lru_cache

from .cluster import ROOT

DOCS = "https://github.com/shritej6/team-spirit/blob/main/"
STORY, INSIDE, MORE = "The change of a running web server", "What Virtax is needed for, and what not", "More examples of the same engine"


def _read(name: str):
    return json.loads((ROOT / "results" / name).read_text())


def _must(true: bool, test: str) -> None:
    if not true:
        raise ValueError(f"the result of this test no longer fits what the page says: {test}")


def _thousands() -> list[dict]:
    """The last line of each record of 1,000 upgrades: one record for each version of the shield."""
    files = sorted((ROOT / "results").glob("shield-upgrades*.jsonl"))
    return [json.loads(file.read_text().splitlines()[-1]) for file in files]


def thousand() -> str:
    """Version 4 is the first one after the fix of the fault that the killed upgrade found."""
    found = _thousands()
    _must(len(found) >= 4 and all((one["upgrades"], one["failed"], one["errors"]) == (1000, 0, 0) for one in found), "thousand")
    return (f"1,000 normal changes with each of {len(found)} versions of our tool, on plain Linux. None failed, and no connection was lost. "
            "But the first three versions had the fault that you see in the first run. Only killing the change at each step found it.")


def live() -> str:
    """Copies of the live server. A planted fault has no fresh start to compare with."""
    states = [one for one in _read("live-after.json") if "fresh" in one]
    wrong = [one for one in states if one["live"]["customers_wrong"] or not one["live"]["upgraded"]
             or one["outcomes"]["copy of the live machine"] != "passed"]
    _must(not wrong, "live")
    other = sum(not one["same"] for one in states)
    return (f"We tried {len(states)} states of a live server. In each, every copy passed, then the live server completed the change, and no customer "
            f"was cut off. A fresh start from its disk gave another answer in {other} of the {len(states)}.")


def power() -> str:
    found = _read("power.json")
    rows = {how: [row for row in found["pairs"] if row["how"] == how] for how in ("now", "config")}
    both = sum(row["both pass"] for row in rows["now"])
    _must(both == sum(value for row in rows["now"] for name, value in row.items() if name not in ("how", "age")), "power")
    cut = sum(row.get("only the power cut fails", 0) for row in rows["config"])
    _must(cut > 0 and not any("only the kill fails" in row or "both fail" in row for row in rows["config"]), "power, planted")
    return (f"{sum(found['machines'].values()):,} machines. The fixed change passed both a kill and a power cut at all {both} saved instants. "
            f"A fault that we planted passed every kill and failed {cut} power cuts.")


def group() -> str:
    runs = [one for one in _read("group.json") if one["run"].startswith(("held", "apart", "failing", "killed"))]
    _must(not any(one[fault] for one in runs for fault in ("lost", "doubled", "reordered", "impossible", "worlds_without")), "group")
    return (f"{sum(one['group_saves'] for one in runs)} saves of a group of three machines. No message was lost, doubled or out of order. "
            "It is not one atomic snapshot.")


def instant() -> str:
    found = _read("instant.json")
    now, criu = found["instants"]["now"], found["criu"]["now"]
    _must(now["ok"] and now["instants"] == now["steps"] == criu["steps"], "instant")
    saved = criu["nginx_not_held"]["saved"] + criu["nginx_held"]["saved"]
    return (f"Virtax saved the half-done change at {now['instants']} of {now['steps']} steps, and each copy went on from there. CRIU, a Linux tool that "
            f"saves programs, saved nginx at {saved} of {criu['steps']}. It refuses while the change holds nginx still, as its documents say.")


def speed() -> str:
    """The two large cases, with four copies at once, on each runner."""
    hosts = [one for case in ("now", "before") for one in _read("copy-speed-mended.json")["seconds_by_host"][case]["four at once"].values()]
    saved = [100 * (1 - one["copies, after"] / one["copies, before"]) for one in hosts]
    _must(min(saved) > 0, "speed")
    return (f"Yes. A copy was slow at its first write to each part of its memory. We changed Virtax so that it loads that memory before. "
            f"This took {min(saved):.0f} to {max(saved):.0f}% off the time of our two large tests.")


def busy() -> str:
    compared = _read("busy.json")["compared"]
    small, full = compared["open-20 now 53"], compared["past-4000 now 53"]
    _must((small["wins"], full["wins"]) == ("plain", "copies"), "busy")
    copies, plain = ([f"{int(one[way]['seconds']['median'] + 0.5)} s" for one in (small, full)] for way in ("copies", "plain"))
    return (f"Not always. For a small server with 20 customers, 53 copies took {copies[0]} and plain restarts {plain[0]}. With 4,000 earlier "
            f"customers in its memory, copies took {copies[1]} and plain restarts {plain[1]}. Plain restarts find the same failures.")


def packages() -> str:
    found = _read("packages.json")["instants"]
    rows = [one for one in found if one["how"] in ("apt", "module", "unsafe", "module-unsafe")]
    _must(not any(name.startswith("only") for one in rows for name in one), "packages")
    held, both = (sum(one.get(name, 0) for one in rows if one["age"] == 0) for name in ("instants", "both fail"))
    return (f"{held} instants. A kill and a power cut ended the same way at each one. At {both} of them the usual repair commands "
            "were not enough, and the package had to be installed again by its name.")


def valkey() -> str:
    found = _read("valkey-211.json")
    return f"{found['failed_cases']} of {found['cases']} cases do not recover. An election must behave like that: it is no fault."


def ibm() -> str:
    found = _read("ibm-comparison.json")["circuits"]
    _must(all(again["equal_to_the_records"] and again["unknown"] == "0" for one in found for again in one["replayed"]), "ibm")
    return (f"{len(found)} small circuits ran once on the real computer, {sum(one['recorded']['shots'] for one in found):,} shots. We replayed its "
            "records in Virtax machines, and each failure rate came out the same. The replay itself uses no quantum computer.")


def own() -> str:
    return ("Yes, if you can change it a little: at each uncertain point it asks our simulated device what goes wrong. "
            "The example, a queue of jobs, runs on a laptop without Virtax.")


# The group, the question, the function that gives the answer, and the document.
TESTS = ((STORY, "Do normal changes, which nobody kills, work?", thousand, "results/README.md#1000-live-upgrades"),
         (STORY, "Does the change work on the server that runs now?", live, "docs/LIVE.md"),
         (STORY, "And if the power goes, not only the program?", power, "docs/POWER.md"),
         (INSIDE, "Can a machine be saved in the middle of a step?", instant, "docs/INSTANT.md"),
         (INSIDE, "Are copies faster than plain restarts?", busy, "docs/BUSY.md"),
         (INSIDE, "Can copies become faster?", speed, "results/README.md#why-were-copies-slow-and-what-did-we-change"),
         (INSIDE, "Can machines that talk to each other be copied together?", group, "docs/GROUPS.md"),
         (MORE, "Ubuntu's own package update, stopped halfway", packages, "docs/PACKAGES.md"),
         (MORE, "A Valkey cluster whose links break during an election", valkey, "results/README.md#a-valkey-cluster-whose-links-break-211-cases"),
         (MORE, "Records of a real quantum computer of IBM", ibm, "ibm/README.md"),
         (MORE, "Can I test a program of my own?", own, "docs/OWN_PROGRAM.md"))


@lru_cache
def tests() -> list[dict[str, str]]:
    """Every test for the page, in the order of TESTS."""
    return [{"group": group, "asked": asked, "found": found(), "link": DOCS + file} for group, asked, found, file in TESTS]
