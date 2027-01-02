#!/usr/bin/env python3
"""Scans a server and proposes an upgrade plan.

usage: planner.py HOST:PORT --openssl 3.0.13 [--rules]
Prints JSON: the facts of the scan, the plan, who made it, and a note.
Claude proposes; the format check, the rehearsal and the judge decide. Without
a working answer from Claude, the plan comes from fixed rules. Only the OpenSSL
version and the names of the groups are sent, never an address or a host name.
Needs `pip install anthropic` and ANTHROPIC_API_KEY for the AI part.
"""
import argparse
import json
import sys

from nginx import Refused
from plan import SCHEMA, by_rules, parse
from probe import NoAnswer, accepted, chosen

MODEL = "claude-opus-5-6"
TASK = """Propose a plan that moves this nginx server to quantum-safe key exchange.
Today's clients must keep working, and nothing weaker may be allowed.
The first group must be X25519MLKEM768. Facts measured on the server:
"""


def scan(address):
    """The key exchange that the server picks, and each one that it accepts."""
    return {"chosen": chosen(address), "accepted": accepted(address)}


def ask_claude(facts):
    """(text of a proposed plan, model that wrote it). Raises when there is no
    usable answer. Another model can answer when the first one declines."""
    import anthropic                      # only here: the rules work without this package
    client = anthropic.Anthropic(timeout=60, max_retries=1)
    answer = client.beta.messages.create(
        model=MODEL, max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": TASK + json.dumps(facts)}])
    if answer.stop_reason != "end_turn":
        raise Refused(f"no usable answer: {answer.stop_reason}")
    return "".join(block.text for block in answer.content if block.type == "text"), answer.model


def propose(facts, ask=ask_claude):
    """A plan, who made it, and a note that says why it is not from AI.

    `ask` is the function that asks the model, or None to use the rules only."""
    fallback = by_rules(facts["openssl"], facts["accepted"])
    if ask is None:
        return {"plan": fallback, "by": "rules", "note": "AI was not asked"}
    try:
        text, model = ask(facts)
        return {"plan": parse(text), "by": model, "note": ""}
    except Exception as error:            # any AI failure must end in the rules
        return {"plan": fallback, "by": "rules", "note": f"{type(error).__name__}: {error}"}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("server", metavar="HOST:PORT")
    parser.add_argument("--openssl", required=True, help="from `shield.py status`")
    parser.add_argument("--rules", action="store_true", help="do not ask AI")
    args = parser.parse_args()
    host, _, port = args.server.rpartition(":")
    try:
        facts = {**scan((host.strip("[]"), int(port))), "openssl": args.openssl}
        proposal = propose(facts, None if args.rules else ask_claude)
        parse(json.dumps(proposal["plan"]))      # the plan of the rules is checked too
    except (NoAnswer, Refused) as error:
        print(json.dumps({"error": str(error)}))
        return 1
    print(json.dumps({"facts": facts, **proposal}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
