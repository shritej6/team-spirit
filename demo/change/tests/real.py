"""Real machines for the tests in test_fake.py, so that the same tests run on the real `vx change`.

Needs a cluster that runs the programs with our patches, VIRTAX_API and VIRTAX_API_KEY, and the
image in CHANGE_IMAGE. The command is the one in CHANGE_VX. Makes machines and removes them.
"""

import json
import os
import subprocess
import time
import unittest

VX = os.environ.get("CHANGE_VX", "vx").split()
IDS = {}  # of the machines of the running test, by name


def said(words):
    """The words as the real command needs them: `vx machine` knows a machine by its id alone,
    and JSON is printed only when it is asked for."""
    if words[0] == "machine":
        words = (*words[:2], IDS[words[2]], *words[3:])
    return words if "--json" in words or words[1] == "exec" else [*words, "--json"]


def answer(text):
    """What it printed, without the lines before the JSON that tell a person what it is doing."""
    place = text.find("{\n") if "{\n" in text else text.find('{"')
    return text[place:] if place >= 0 else text


def vx(*words):
    done = subprocess.run([*VX, *words], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL,
                          timeout=300)
    if done.returncode:
        raise RuntimeError(f"vx {' '.join(words[:3])} ended with {done.returncode}: {done.stderr or done.stdout}")
    return done.stdout


def ask(*words):
    return json.loads(vx(*words[:2], "--json", *words[2:]))


class Cluster(unittest.TestCase):
    """Starts machines that hold the file `version`, and removes what came since."""

    base = None  # the disk that all machines start from

    def boot(self, *names):
        if Cluster.base is None:
            Cluster.base = ask("disk", "from-image", os.environ["CHANGE_IMAGE"], "--architecture", "x86-64",
                               "--name", "change-base")["id"]
            vx("disk", "wait", Cluster.base)
        self.before, self.changes = self.listed(), set()
        self.addCleanup(self.remove)
        for name in names:
            disk = ask("disk", "copy", Cluster.base, "--name", name)["id"]
            vx("disk", "wait", disk)
            IDS[name] = ask("machine", "create", disk, "--name", name, "--cpus", "1", "--memory", "256M", "--wait",
                            "--", "sleep", "1000000")["id"]
            vx("machine", "exec", IDS[name], "--no-terminal", "--", "sh", "-c", "echo old > version")

    @staticmethod
    def listed():
        """All machines, points and disks of the cluster, by kind and id."""
        return {(kind, row["id"]) for kind in ("machine", "point", "disk")
                for rows in ask(kind, "list").values() if isinstance(rows, list) for row in rows}

    def remove(self):
        """Ends the changes of this test, and then removes what came since the start."""
        end = time.monotonic() + 90
        for change in self.changes:
            for word in ("abort", "commit"):  # one of them waits until the change is over
                subprocess.run([*VX, "change", word, change], check=False, capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=60)
        while new := self.listed() - self.before:
            for kind in ("machine", "point", "disk"):
                for one in [key[1] for key in new if key[0] == kind]:
                    if kind == "machine":
                        subprocess.run([*VX, "machine", "stop", one, "--force", "--wait"], check=False,
                                       capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
                    subprocess.run([*VX, kind, "remove", one], check=False, capture_output=True,
                                   stdin=subprocess.DEVNULL, timeout=60)
            self.assertLess(time.monotonic(), end, f"could not be removed: {new}")
