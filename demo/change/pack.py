"""Packs the raw records of whole runs into files for the repository, since GitHub deletes artifacts.

usage: pack.py FOLDER RUN...      writes FOLDER/RUN/trials-NAME.tar.xz, and prints each size and SHA-256

The same records give the same file. A folder in which an id, an address or the path of a home
folder stands is refused, also inside a compressed file.
"""
import gzip
import hashlib
import io
import re
import sys
import tarfile
import tempfile
from pathlib import Path

import numbers_out
import record

PRIVATE = re.compile(record.PRIVATE.pattern + r"|/home/|/Users/")


def text(path):
    data = path.read_bytes()
    return (gzip.decompress(data) if path.suffix == ".gz" else data).decode("utf-8")


def pack(folder, target):
    """Writes one folder of records. Nothing in the file tells when or by whom it was made."""
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    if bad := [path.name for path in files if PRIVATE.search(text(path))]:
        raise SystemExit(f"refused: an id, an address or a home folder stands in {folder.name}: {', '.join(bad)}")
    with tarfile.open(target, "w:xz", preset=9) as made:
        for path in files:
            data, about = path.read_bytes(), tarfile.TarInfo(f"{folder.name}/{path.relative_to(folder)}")
            about.size = len(data)
            made.addfile(about, io.BytesIO(data))


def main(words):
    if len(words) < 2 or not all(run.isdigit() for run in words[1:]):
        sys.exit(__doc__[__doc__.index("usage:"):].split("\n\n")[0])
    whole = 0
    with tempfile.TemporaryDirectory() as place:
        for run in dict.fromkeys(words[1:]):
            into, out = Path(place) / run, Path(words[0]) / run
            into.mkdir()
            out.mkdir(parents=True, exist_ok=True)
            for _, folder in numbers_out.fetch(run, into):
                target = out / f"{folder.name}.tar.xz"
                pack(folder, target)
                data = target.read_bytes()
                whole += len(data)
                print(f"{hashlib.sha256(data).hexdigest()}  {run}/{target.name}  {len(data)} bytes")
    print(f"{whole} bytes in all")


if __name__ == "__main__":
    main(sys.argv[1:])
