"""Is it our machine without a network that stops apt's repair? The same update in a
container that has the network: apt downloads all that it asks for. It is killed just
before one step, and the owner types the same commands.

usage: network.py STEP...     in a fresh container, after setup.sh. Prints one line.
"""
import json
import os
import subprocess
import sys

import disk_steps
import owner


def with_network(words):
    """The same command, now allowed to download."""
    return [word for word in words if word != "--no-download"]


def state():
    """What dpkg reports, the versions, and files of neither version."""
    there = owner.packages()
    return {name: there[name] for name in ("audit", "versions", "broken")}


def main(step):
    """Kills the update just before the first step of this name. Then runs each command of the
    owner in turn, and prints what it said and what was there after it."""
    subprocess.run(["apt-get", "clean"], check=True)
    try:
        disk_steps.follow(with_network(owner.UPDATE), [step, 1], disk_steps.kill_followed, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
        raise SystemExit(f"the update never came to: {step}")
    except disk_steps.Killed:
        pass
    said = {"killed_before": step, "found": state()}
    for name, words in (("configure", owner.CONFIGURE), ("fix", with_network(owner.FIX)), ("again", with_network(owner.UPDATE))):
        said[name] = {"command": owner.run(*words), **state()}
    if marked := owner.to_reinstall(said["again"]):
        said["reinstall"] = {"marked": marked, "command": owner.run(*with_network(owner.REINSTALL), *marked),
                             "update": owner.run(*with_network(owner.UPDATE)), **state()}
    print(json.dumps(said))


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]))
