"""Does this kernel tell which pages a process wrote? Linux calls this soft-dirty,
and our second patch of the machine monitor needs it. Prints one line of JSON: what
the configuration of the kernel says, and what the kernel says of three pages after
the order to begin: written again, written only before the order, and only read.

usage: marks.py
"""
import json
import mmap
import os
import platform
from pathlib import Path

PAGE = mmap.PAGESIZE
# Bits 55 and 63 of an entry of /proc/PID/pagemap (Linux, pagemap.rst).
WRITTEN, PRESENT = 1 << 55, 1 << 63


def configured():
    """The line of the kernel's own configuration, or None if it is not there."""
    config = Path("/boot", f"config-{platform.release()}")
    lines = config.read_text().splitlines() if config.exists() else []
    return next((line for line in lines if "CONFIG_MEM_SOFT_DIRTY" in line), None)


def address(number):
    """Where the kernel has mapped the file of this number in this process."""
    for line in Path("/proc/self/maps").read_text().splitlines():
        fields = line.split()
        if fields[4] == str(number):
            return int(fields[0].split("-")[0], 16)
    raise LookupError("the mapping is not in /proc/self/maps")


def tried():
    """What the page map says after the order, for each of the three pages. An error
    of the system call goes up: then the kernel does not take the order at all."""
    file = os.memfd_create("marks")
    os.ftruncate(file, 3 * PAGE)
    memory = mmap.mmap(file, 3 * PAGE)
    memory[0] = memory[PAGE] = 1
    # 4 clears the mark of every page. From here on Linux marks each page that is written.
    Path("/proc/self/clear_refs").write_text("4")
    memory[0] = 2
    assert memory[2 * PAGE] == 0
    with open("/proc/self/pagemap", "rb", buffering=0) as pages:
        pages.seek(address(os.fstat(file).st_ino) // PAGE * 8)
        entries = [int.from_bytes(pages.read(8), "little") for _ in range(3)]
    return [{"mapped": bool(entry & PRESENT), "written": bool(entry & WRITTEN)} for entry in entries]


if __name__ == "__main__":
    again, before, read = tried()
    print(json.dumps({
        "kernel": platform.release(), "machine": platform.machine(), "configuration": configured(),
        "order_taken": True, "written_again": again, "written_before": before, "only_read": read,
        "tells": again["written"] and not before["written"] and not read["written"]}))
