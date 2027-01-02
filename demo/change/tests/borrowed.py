"""Finds the parts of this test that others wrote: the practice command, the judge and the
two servers are Venkata's, and the cluster with a client outside is from change/s4-proof.

Once they are in this tree they are taken from it. Until then they come from the commits
below, unchanged. Nothing of them is committed on this branch.

usage: borrowed.py PATH...     puts each where it will be in this tree (for a runner)
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FAKE, JUDGE = "9e0a85e229b6d06474dc7b320f01e7985485cd3a", "1cd8295ddd284b90ff96eb1ae6921c45f07be8b8"
ONE, TWO = "569eb407da83d4b6ae9651466cfac0cfe6372131", "87a6555ea02a22c9c2bf4408a7e56751d9001d08"
PARTS = {  # from claude/project-thread-zlubjk, change/v6, change/s4-proof and change/v7
    "demo/change/fake_vx.py": FAKE, "checker/whole.py": JUDGE, "demo/hold/cluster.sh": ONE,
    "demo/change/servers.sh": TWO, "demo/change/lose.sh": TWO,
}


def part(path):
    """Where this file is now."""
    here = ROOT / path
    if here.exists():
        return here
    commit = PARTS[path]
    there = Path(tempfile.gettempdir()) / f"borrowed-{commit[:12]}" / path
    if not there.exists():
        git = ["git", "-C", str(ROOT)]
        if subprocess.run([*git, "cat-file", "-e", commit], capture_output=True, check=False).returncode:
            subprocess.run([*git, "fetch", "--quiet", "--depth", "1", "origin", commit], check=True)
        text = subprocess.run([*git, "show", f"{commit}:{path}"], capture_output=True, check=True).stdout
        there.parent.mkdir(parents=True, exist_ok=True)
        new = there.with_suffix(f".{id(text)}")
        new.write_bytes(text)
        new.chmod(0o755)
        new.rename(there)
    return there


if __name__ == "__main__":
    for name in sys.argv[1:]:
        found = part(name)
        if found != ROOT / name:
            (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(found, ROOT / name)
            print(f"{name} from {PARTS[name]}")
