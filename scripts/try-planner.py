#!/usr/bin/env python3
"""Asks real Claude for upgrade plans and records every answer, good or bad.

Run it with scripts/try-planner.sh, which installs the Claude library.
The API key is typed at a hidden prompt, used by this process, and never saved
or printed. The questions are facts measured on two real nginx servers with the
settings named below. scripts/test-rehearsal.sh then tries the recorded plan.
"""
import argparse
import getpass
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shield"))
import planner  # noqa: E402
from probe import CLASSIC, NEW  # noqa: E402

KEYS = ("sk-ant-api", "sk-ant-usr")  # the Console makes both kinds
# What was measured on the two servers: the key exchange chosen, those accepted, and OpenSSL.
CASES = {
    "Ubuntu's own settings":
        {"chosen": "X25519", "accepted": list(CLASSIC), "openssl": "3.0.13"},
    "ssl_ecdh_curve secp384r1:X25519":
        {"chosen": "X25519", "accepted": ["X25519", "P-384"], "openssl": "3.0.13"},
}
# What a person can do about each error of the Claude library, by the name of the error.
HINTS = {
    "AuthenticationError": "Claude refused the key. Copy it again and rerun.",
    "PermissionDeniedError": "This key may not use the model.",
    "BadRequestError": "Does the key have Scope set to one workspace, and is there credit at "
                       "https://platform.claude.com/settings/billing ?",
    "APIConnectionError": "Claude could not be reached. Check the internet connection.",
}


def problems(facts, proposal):
    """What is wrong with an answer, judged as shield/judge.py would."""
    if proposal["by"] == "rules":
        return [f"no usable plan from Claude: {proposal['note']}"]
    plan, found = proposal["plan"], []
    lost = [g for g in facts["accepted"] if g not in plan["groups"]]
    added = [g for g in plan["groups"] if g not in facts["accepted"] + [NEW]]
    if lost:
        found.append(f"locks out clients that need {', '.join(lost)}")
    if added:
        found.append(f"also allows {', '.join(added)}")
    if plan["target"]["version"] != facts["openssl"]:
        found.append("wrong OpenSSL version")
    return found


def run(times, ask=planner.ask_claude):
    """Every answer in order. Stops at once when Claude cannot be used at all."""
    answers = []
    for name, facts in CASES.items():
        for _ in range(times):
            start = time.monotonic()
            proposal = planner.propose(facts, ask)
            hint = HINTS.get(proposal["note"].split(":")[0])
            if proposal["by"] == "rules" and hint:
                raise SystemExit(f"Stopped, nothing saved. {hint}\n{proposal['note'][:400]}")
            found = problems(facts, proposal)
            answers.append({"case": name, "facts": facts, **proposal, "problems": found,
                            "seconds": round(time.monotonic() - start, 1)})
            print(f"{'BAD ' if found else 'good'} {proposal['by']}, {name}: "
                  f"{'; '.join(found) or ':'.join(proposal['plan']['groups'])}", flush=True)
    return answers


def key():
    """The key: typed, or already set for this one command. Other settings that
    could send it to a place other than Claude are ignored."""
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS"):
        os.environ.pop(name, None)
    typed = os.environ.get("ANTHROPIC_API_KEY") or getpass.getpass(
        "Paste your Claude API key and press Enter (nothing will show): ")
    typed = typed.strip()
    if not typed.startswith(KEYS):
        raise SystemExit(f"That is not a Claude API key. It starts with {' or '.join(KEYS)}. Nothing was sent.")
    os.environ["ANTHROPIC_API_KEY"] = typed
    return typed


def save(path, answers, secret):
    """Writes the answers with the version of the shield that asked. Refuses when the key is in them."""
    code = subprocess.run(["git", "rev-parse", "HEAD:shield"], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout.strip()
    text = json.dumps({"shield_code": code, "asked_model": planner.MODEL,
                       "day": time.strftime("%Y-%m-%d", time.gmtime()),
                       "answers": answers}, indent=1) + "\n"
    if secret in text:
        raise SystemExit("Stopped, nothing saved: the key would have been in the results.")
    path.write_text(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--times", type=int, default=3, help="questions for each server")
    parser.add_argument("--out", type=Path, default=ROOT / "results/planner-claude.json")
    args = parser.parse_args()
    secret = key()
    answers = run(args.times)
    save(args.out, answers, secret)
    good = sum(not a["problems"] for a in answers)
    print(f"{good} of {len(answers)} plans are good. Saved in {args.out}, without the key.")
    return 0 if good == len(answers) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except EOFError:
        sys.exit("No key was given. Nothing was sent.")
