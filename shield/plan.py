"""Upgrade plans: the strict format check, and the plan that needs no AI.

A plan names the server software, its OpenSSL version and the key exchanges
("groups") that it must accept, in order. The format is section 4 of
docs/INTERFACES.md. A plan is data only. Anything unknown is refused, because a
plan can come from an AI model.
"""
import json
import re

from nginx import Refused
from probe import GROUPS, NEW

METHOD = "group-table"  # the only method: the agent exchanges OpenSSL's table of groups
# The JSON schema that Claude must follow. parse() checks each answer again, and more strictly.
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["target", "groups", "method"],
    "properties": {
        "target": {
            "type": "object", "additionalProperties": False,
            "required": ["process", "library", "version"],
            "properties": {"process": {"type": "string", "enum": ["nginx"]},
                           "library": {"type": "string", "enum": ["libssl.so.3"]},
                           "version": {"type": "string"}}},
        "groups": {"type": "array", "items": {"type": "string", "enum": list(GROUPS)}},
        "method": {"type": "string", "enum": [METHOD]}}}


def _once(pairs):
    """For json.loads, which otherwise keeps the last of two equal fields and says nothing."""
    if len({key for key, _ in pairs}) != len(pairs):
        raise Refused("a field appears twice")
    return dict(pairs)


def _fields(value, names, where):
    """Refuses a value that is not an object with exactly these fields."""
    if not isinstance(value, dict):
        raise Refused(f"{where} is not an object")
    if set(value) != names:
        raise Refused(f"{where} must have exactly these fields: {', '.join(sorted(names))}")


def parse(text):
    """The plan in this text. Raises Refused with the reason when any part is not as expected."""
    if len(text) > 10_000:
        raise Refused("the plan is too long")
    try:
        plan = json.loads(text, object_pairs_hook=_once)
    except (ValueError, RecursionError) as error:
        raise Refused("the plan is not JSON") from error
    _fields(plan, {"target", "groups", "method"}, "the plan")
    target, groups = plan["target"], plan["groups"]
    _fields(target, {"process", "library", "version"}, "the target")
    if target["process"] != "nginx" or target["library"] != "libssl.so.3":
        raise Refused("only nginx with libssl.so.3 is supported")
    version = target["version"]
    if not isinstance(version, str) or not re.fullmatch(r"3\.0\.[0-9]{1,3}", version, re.A):
        raise Refused("only OpenSSL 3.0 is supported")
    if plan["method"] != METHOD:
        raise Refused("unknown method")
    if not isinstance(groups, list) or not all(isinstance(g, str) and g in GROUPS for g in groups):
        raise Refused("unknown group")
    if len(set(groups)) != len(groups):
        raise Refused("a group appears twice")
    if groups[:1] != [NEW]:
        raise Refused(f"the first group must be {NEW}")
    return plan


def by_rules(version, accepted):
    """The plan without AI: the new group first, then each group that the server accepts today."""
    return {"target": {"process": "nginx", "library": "libssl.so.3", "version": version},
            "groups": [NEW] + [g for g in accepted if g != NEW], "method": METHOD}
