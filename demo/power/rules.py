"""Fixed rules for a machine that was started from a disk alone, as after a power cut.

Right is: nginx runs, serves the right page with the old key exchange, and can be
upgraded again. The facts come from after.py."""
# The quantum-safe key exchange. The shield switches it on in the memory of nginx only,
# so a new start of nginx must not have it.
NEW = "X25519MLKEM768"


def wrong(facts, boot_before):
    """What is wrong after the power cut, in words. Empty when nothing is. Raises
    ValueError, so that there is no verdict, when the machine still has its memory."""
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
    """Whether a copy went on with its memory: it then has the boot id from before the save."""
    return facts["boot"] == facts["boot_now"]
