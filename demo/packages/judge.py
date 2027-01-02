"""Fixed rules for a machine after a package update that was stopped, or ended.
Written and committed before the first full run. What is unknown is never passed.

A failure is a loss that the owner or a customer really has:
  1. a customer from before gets nothing, also when it connects again; a new one
     does not get the right page; a download that had begun is cut off or wrong
  2. nginx does not start again, or serves a wrong page then
  3. nginx does not start after the two usual repair commands
  4. the update cannot be run again to its end, or something is open or damaged then
Only a note, because dpkg's manual says that it can be so: dpkg reports a package
that is not finished, files of two versions are on the disk until the repair, and
the two usual commands are not enough, so that the update must be run again.
"""
GOOD, AGAIN = "good", "good, connected again"
MEMORY, DISK = ("kill", "end"), ("power", "restart")     # the fates with memory, and without
REAL = ("apt", "unsafe", "module", "module-unsafe")


def served(counts):
    """What is wrong with the answers that customers got."""
    return [f"{count} times {came}" for came, count in counts.items() if came not in (GOOD, AGAIN)]


def not_started(start, when):
    """What is wrong with an nginx that should run, in words. `when` says at which moment."""
    if not start["runs"]:
        return [f"nginx does not start {when}: {(start['said'] or 'it says nothing').strip()[-200:]}"]
    return [f"a new customer {when}: {what}" for what in served(start["new"]) or ([] if start["new"] else ["no answer"])]


def open_or_damaged(there, when):
    """What dpkg still reports as open, and files that are damaged or of neither version."""
    audit, found = there["audit"], []
    if audit["code"] != 0 or audit["said"]:
        found.append(f"dpkg --audit {when}: {audit['said'][-200:] or audit['code']}")
    if there["damaged"]:
        found.append(f"damaged files {when}: {'; '.join(there['damaged'][:3])}")
    if there["broken"]:
        found.append(f"files of neither version {when}: {'; '.join(there['broken'][:3])}")
    return found


def customers(facts):
    """What customers lost while the machine ran on. Only a machine with memory has them."""
    seen = facts["customers"]
    wrong = [f"a customer from before: {what}" for what in served(seen["old"])]
    if not seen["old"]:
        wrong.append("no customer from before was asked")
    return wrong + not_started({**seen, "said": "it is gone"}, "while the server runs on") + seen["download"]


def last_time(facts, newest):
    """What is wrong after the update ran once more (rule 4)."""
    again = facts["again"]
    wrong = [] if again["command"]["code"] == 0 else [f"the update cannot be run again: {again['command']['said'][-200:]}"]
    if again["versions"] != newest:
        wrong.append("after the second update not every package is new")
    return wrong + open_or_damaged(again, "after the second update") + not_started(again["start"], "after the second update")


def wrong(fate, how, facts, boot_before, newest):
    """What is lost, in words. Empty when nothing is. Raises ValueError, so that there is no
    verdict, when the machine is not the one that this fate needs."""
    if (fate in MEMORY) != (facts.get("boot_now", facts["boot"]) == boot_before):
        raise ValueError("memory was kept or lost against the plan: no verdict")
    if fate in DISK and facts["memory_notes"]:
        raise ValueError("this machine kept its memory: it is no power cut")
    if fate == "kill" and facts["ended"] != "killed":
        raise ValueError(f"the change was not killed: {facts['ended']}")
    found = customers(facts) if fate in MEMORY else []
    found += not_started(facts["start"], "before the repair")
    if fate in ("end", "restart") and how in REAL:      # an update that ended needs no repair
        found += open_or_damaged(facts["found"], "after an update that ended")
        if facts["found"]["versions"] != newest:
            found.append("the update ended, and not every package is new")
    if fate == "end" and facts["ended"] != 0:
        found.append(f"the change that went on ended with {facts['ended']}")
    found += not_started(facts["repaired"]["start"], "after the repair")
    return found + last_time(facts, newest)


def notes(facts, before, newest):
    """What the owner meets and can repair: short fixed words, to be counted."""
    there, found = facts["found"], []
    if there["audit"]["said"] or there["audit"]["code"]:
        found.append("dpkg reports an unfinished package")
    if there["damaged"]:
        found.append("files are not as their package says")
    if there["broken"]:
        found.append("files of neither version")
    if len(facts["repaired"]["commands"]) > 1:
        found.append("dpkg --configure -a was not enough")
    if open_or_damaged(facts["repaired"], ""):
        found.append("the two repair commands were not enough")
    last = facts.get("reinstalled")
    if last:
        done = last["versions"] == newest and not open_or_damaged(last, "") and not not_started(last["start"], "")
        found.append("a reinstall by name completed the update" if done else "even a reinstall by name did not help")
    versions = there["versions"]
    found.append("all new" if versions == newest else "all old" if versions == before else "between old and new")
    empty = [path for path, size in there["files"].items() if not size and path.endswith((".dpkg-new", ".dpkg-tmp"))]
    return found + (["empty files that dpkg had not finished with"] if empty else [])


def healthy_but_not(fate, facts):
    """Whether customers see nothing, and the next start of nginx would fail."""
    return fate == "kill" and not customers(facts) and bool(not_started(facts["start"], ""))
