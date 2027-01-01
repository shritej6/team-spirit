"""Fixed rules for a machine that was started from a disk alone."""
NEW = "X25519MLKEM768"


def wrong(facts, boot_before):
    """What is wrong after the power cut, in words. Empty when nothing is."""
    if facts["boot"] == boot_before or facts["memory_notes"]:
        raise ValueError("this machine kept its memory: it is no power cut")
    if not facts["nginx_runs"]:
        return [f"nginx does not start: {facts['nginx_said'].strip() or 'it says nothing'}"]
    found = []
    if facts["page"] != "good":
        found.append(f"a new customer: {facts['page']}")
    if NEW in facts["key_exchange"]:
        found.append("quantum-safe after a restart, which nobody did")
    elif facts["shield_says"] != "old":
        found.append(f"the shield says {facts['shield_says']!r}, but the key exchange is the old one")
    return found + facts["again"]


def kept_memory(facts):
    """A copy with memory goes on: the same start of the kernel."""
    return facts["boot"] == facts["boot_now"]
