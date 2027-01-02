"""Finds the parts of this test that others wrote: the practice command, the judge and the
two servers are Venkata's, and the cluster with a client outside is from change/s4-proof.

Once they are in this tree they are taken from it. Until then they come from the commits
below, unchanged. Nothing of them is committed on this branch.

usage: borrowed.py PATH...     puts each where it will be in this tree (for a runner)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FAKE, JUDGE, CUSTOMERS = "be8e229b1db8d2f57723cb6e44f75845fdddec4a", "dd3b2468601d41d6abf0b2c7a6c9388bc981a2b7", \
    "20c008395ab0311615929c6fecf67a46e1b74b15"
ONE, TWO = "8240c6d736831ffff41bd978a333f001c3f4c46b", "dd247e51db14e425e4f099feb077393c3a482ab5"
PARTS = {  # from claude/project-thread-zlubjk, change/v6, change/v5, change/s4-proof and change/v7
    "demo/change/fake_vx.py": FAKE, "checker/whole.py": JUDGE,
    "demo/change/book.py": CUSTOMERS, "demo/change/client.py": CUSTOMERS, "demo/hold/cluster.sh": ONE,
    "demo/change/servers.sh": TWO, "demo/change/lose.sh": TWO,
}


def git(*words):
    """What git prints for this repository, as bytes."""
    return subprocess.run(["git", "-C", str(ROOT), *words], capture_output=True, check=True).stdout


def cache():
    """A folder in the home of this user, where nobody else can write."""
    folder = Path.home() / ".cache" / "team-spirit-borrowed"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def part(path):
    """Where this file is now. A kept one is used only if it is exactly that of the commit."""
    here = ROOT / path
    if here.exists():
        return here
    commit = PARTS[path]
    if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", commit], capture_output=True, check=False).returncode:
        git("fetch", "--quiet", "--depth", "1", "origin", commit)
    there, want = cache() / commit / path, git("rev-parse", f"{commit}:{path}")
    if not there.is_file() or there.is_symlink() or git("hash-object", "--no-filters", str(there)) != want:
        there.parent.mkdir(parents=True, exist_ok=True)
        new = there.with_name(f"{there.name}.{os.getpid()}")
        new.write_bytes(git("show", f"{commit}:{path}"))
        new.chmod(0o700)
        new.replace(there)
    return there


if __name__ == "__main__":
    for name in sys.argv[1:]:
        found = part(name)
        if found != ROOT / name:
            (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(found, ROOT / name)
            print(f"{name} from {PARTS[name]}")
