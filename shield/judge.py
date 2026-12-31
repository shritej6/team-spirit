"""Decides about a rehearsal. Fixed rules on measured facts; AI has no vote."""
from probe import NEW

MAX_PAUSE_US = 250_000


def problems(facts, plan):
    """Every reason to refuse. An empty list means the plan may be applied."""
    if facts.get("error"):
        return [f"the rehearsal failed: {facts['error']}"]
    before, during, after = facts["before"], facts["during"], facts["after"]
    lost = [g for g in before["accepted"] if g not in during["accepted"]]
    added = [g for g in during["accepted"] if g not in before["accepted"] + [NEW]]
    held = facts["held_connections"]
    rules = [
        (before["openssl"] == plan["target"]["version"],
         f"the server has OpenSSL {before['openssl']}, not {plan['target']['version']}"),
        (during["chosen"] == NEW, "new clients did not get the new key exchange"),
        (not lost, f"clients that need {', '.join(lost)} would be locked out"),
        (not added, f"the plan would also allow {', '.join(added)}"),
        (during["new_client"] == before["answer"], "a quantum-safe client got a wrong answer"),
        (during["old_client"] == before["answer"], "an older client got a wrong answer"),
        (held > 0, "no connection could be held open, so dropped ones would go unseen"),
        (during["held_ok"] == held and after["held_ok"] == held, "open connections were lost"),
        (before["processes"] == during["processes"] == after["processes"],
         "nginx processes were replaced"),
        (after["accepted"] == before["accepted"] and after["chosen"] == before["chosen"],
         "undo did not restore the old state"),
        (max(facts["paused_us"], default=0) <= MAX_PAUSE_US, "nginx was paused for too long"),
    ]
    return [reason for passed, reason in rules if not passed]
