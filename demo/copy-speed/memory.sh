# Does a copy have exactly the memory of the machine that it was copied from? Does
# it see what another copy writes? This program runs in the machine. It fills 64 MB
# and asks /dev/qpu0 for its number: there the machine is copied. Each copy looks at
# every page. Then it writes its own number into half of the pages, and looks at all
# of them again while other copies do the same.
# shellcheck shell=sh
exec python3 -B - >&2 <<'PYTHON'
import mmap
import sys
import time

sys.path.insert(0, "/opt/nginx-start")
from qpu import Qpu  # noqa: E402

PAGE, PAGES = 4096, 16384
TOGETHER = 2                              # seconds that a copy stays, for others to run


def text(number, writer):
    """What a page holds: the same words to its end."""
    return f"copy-mark page {number:8} by {writer:8} ".encode().ljust(64, b".") * (PAGE // 64)


def wrong(memory, writer_of):
    """The pages that do not hold what they should, in words."""
    found = [(at, bytes(memory[at * PAGE:at * PAGE + 40])) for at in range(PAGES)
             if memory[at * PAGE:(at + 1) * PAGE] != text(at, writer_of(at))]
    return f"{len(found)} pages are wrong, the first {found[0]}" if found else ""


memory = mmap.mmap(-1, PAGE * PAGES, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
for at in range(PAGES):
    memory[at * PAGE:(at + 1) * PAGE] = text(at, "parent")
qpu = Qpu()
(number,) = qpu.draw("mark")
me = f"copy {number}"
found = wrong(memory, lambda at: "parent")
if found:
    found = f"before this copy wrote: {found}"
else:
    for at in range(number % 2, PAGES, 2):
        memory[at * PAGE:(at + 1) * PAGE] = text(at, me)
    time.sleep(TOGETHER)
    found = wrong(memory, lambda at: me if at % 2 == number % 2 else "parent")
qpu.verdict(not found, found or f"{PAGES} pages are right, before and after this copy wrote half")
PYTHON
