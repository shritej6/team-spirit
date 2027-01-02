"""Finds what must not leave the computer that ran: keys, addresses, ids, memory.

It knows what such things usually look like, so it can miss one. The first protection
is that a package takes only world records, models and steps.
"""
from __future__ import annotations

import ipaddress
import re

# Four numbers with dots. The name of a world, such as root:0.1.1.0, looks the same and is left out.
NUMBERS = re.compile(r"(?<![\w.])(?<!root:)\d{1,3}(?:\.\d{1,3}){3}(?![\w.]*\w)")
# An IPv6 address. A time such as 12:30:45 fits too, so `_addresses` looks at each one again.
COLONS = re.compile(r"(?<![\w:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?![\w:])")
LONG = re.compile(r"[A-Za-z0-9+_=-]{32,}")
SIGNS = {
    "a private key": re.compile(r"PRIVATE KEY"),
    "a key": re.compile(r"\b(?:sk-[\w-]{12,}|gh[a-z]_\w{16,}|github_pat_\w+|AKIA[A-Z0-9]{12,}|eyJ[\w-]{12,})"),
    "a password or a token": re.compile(
        r"(?i)\b(?:password|passwd|secret|token|api[ _-]?key|authorization|bearer)\b['\"]?\s*[:=]\s*\S"),
    "an id of a machine, point or organisation": re.compile(r"\b(?:[a-z]{2,5}_[0-9a-f]{12,}|org-[0-9a-f]{8})"),
    "a web address": re.compile(r"[a-z]+://(?!127\.0\.0\.1|localhost)", re.I),
    "an e-mail address": re.compile(r"[\w.+-]+@[\w-]+\.\w+"),
    "a network address": re.compile(r"(?i)\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b"),
    "a memory address": re.compile(r"\b0x[0-9a-fA-F]{6,}"),
}


def _addresses(text: str) -> bool:
    """Whether the text holds a network address other than this computer's own (127.0.0.1 or ::1)."""
    for found in NUMBERS.findall(text) + COLONS.findall(text):
        try:
            if not ipaddress.ip_address(found).is_loopback:
                return True
        except ValueError:      # four numbers, or colons, that are no address
            pass
    return False


def _looks_random(word: str) -> bool:
    """Whether a long word mixes letters and digits, as keys and memory do."""
    return bool(re.search(r"\d", word) and re.search(r"[A-Za-z]", word))


def found_in(text: str) -> list[str]:
    """What `text` seems to hold, in words. It never repeats the thing itself."""
    found = [what for what, sign in SIGNS.items() if sign.search(text)]
    if _addresses(text) and "a network address" not in found:
        found.append("a network address")
    if any(map(_looks_random, LONG.findall(text))):
        found.append("a long code, as a key or memory would be")
    if any(ord(letter) < 32 and letter not in "\t\n" for letter in text):
        found.append("bytes that are not text")
    return found
