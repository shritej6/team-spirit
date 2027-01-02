"""Planted faults: a change that writes a file in place. It makes the file
empty and writes the same words again in two halves, with no fsync and no
rename. Stopped halfway, it leaves half a file. Runs in the machine, in the place
of the upgrade. usage: torn.py TARGET
"""
import os
import sys
from pathlib import Path

TARGETS = {
    "config": Path("/etc/nginx/nginx.conf"),          # nginx needs it to start
    "page": Path("/var/www/html/index.html"),         # what customers get
    "part": Path("/opt/shield/build/agent.so"),       # the upgrade needs it
}


def rewrite(path):
    """Writes the file again in the unsafe way. At the end it has the same words as before."""
    words = path.read_bytes()
    file = os.open(path, os.O_WRONLY | os.O_TRUNC)
    os.write(file, words[:len(words) // 2])
    os.write(file, words[len(words) // 2:])
    os.close(file)


if __name__ == "__main__":
    rewrite(TARGETS[sys.argv[1]])
