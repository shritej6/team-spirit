"""The form of a package: its manifest, its files, and its id."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from checker.ledger import fraction, no_repeated_keys

FORMAT = "evidence 1"
MANIFEST, RECORDS, MODELS, STEPS = "manifest.json", "records.jsonl", "models.json", "steps.json"
KNOWN = {RECORDS, MODELS, STEPS}
MOST_BYTES = 64 * 2**20
FIELDS = {"format", "run", "code", "totals", "files", "checks"}
RUN = {"program": str, "title": str, "where": str, "link": (str, type(None)), "ended_well": bool}
TOTALS = ("failed", "passed", "unknown")
LINK = re.compile(r"https://github\.com/[\w./-]+")
GIT_ID = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
STATES = {"passed", "failed", "not done"}


class Unsound(ValueError):
    """The package is not what it says, or not a package."""


def need(condition: object, problem: str) -> None:
    if not condition:
        raise Unsound(problem)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(data: bytes, name: str) -> object:
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=no_repeated_keys)
    except (ValueError, RecursionError) as error:
        raise Unsound(f"{name} cannot be read: {error}") from None


def read_file(folder: Path, name: str) -> bytes:
    path = folder / name
    need(path.is_file() and not path.is_symlink(), f"{name} is missing, or is not a file")
    need(path.stat().st_size <= MOST_BYTES, f"{name} is larger than {MOST_BYTES} bytes")
    return path.read_bytes()


def check_manifest(manifest: object) -> None:
    """The fields and their kinds, and nothing that is not in the format."""
    need(isinstance(manifest, dict) and set(manifest) == FIELDS,
         f"the manifest needs exactly these fields: {', '.join(sorted(FIELDS))}")
    need(manifest["format"] == FORMAT, f"the format is not {FORMAT!r}")
    run = manifest["run"]
    need(isinstance(run, dict) and set(run) == set(RUN), f"run needs: {', '.join(RUN)}")
    for name, kind in RUN.items():
        need(isinstance(run[name], kind), f"run.{name} has the wrong kind of value")
    need(run["link"] is None or LINK.fullmatch(run["link"]), "run.link is not a page on GitHub")
    _check_named(manifest)
    totals = manifest["totals"]
    need(isinstance(totals, dict) and set(totals) == set(TOTALS), f"totals needs: {', '.join(TOTALS)}")
    for value in totals.values():
        fraction(value)


def _check_named(manifest: dict) -> None:
    code, files, checks = manifest["code"], manifest["files"], manifest["checks"]
    need(code is None or isinstance(code, dict) and code
         and all(isinstance(one, str) and GIT_ID.fullmatch(one) for one in code.values()),
         "code is not a list of Git ids by path")
    need(isinstance(files, dict) and RECORDS in files and set(files) <= KNOWN,
         f"files needs {RECORDS}, and can have {MODELS} and {STEPS}")
    for name, file in files.items():
        need(isinstance(file, dict) and set(file) == {"bytes", "sha256"} and type(file["bytes"]) is int
             and isinstance(file["sha256"], str) and SHA256.fullmatch(file["sha256"]),
             f"{name} needs its size in bytes and its SHA-256")
    need(isinstance(checks, dict) and all(
        isinstance(check, dict) and set(check) == {"state", "why"} and check["state"] in STATES
        and isinstance(check["why"], str) for check in checks.values()), "checks is not a list of checks")


def read_manifest(folder: Path) -> tuple[dict, str]:
    """The manifest and the id of the package."""
    data = read_file(folder, MANIFEST)
    manifest = parse(data, MANIFEST)
    try:
        check_manifest(manifest)
    except TypeError:
        raise Unsound("the manifest has a value of the wrong kind") from None
    return manifest, sha256(data)


def read_files(folder: Path, manifest: dict) -> dict[str, bytes]:
    """Every file, when each is the one that the manifest names and no other is there."""
    found = {path.name for path in folder.iterdir()} - {MANIFEST}
    extra = found - set(manifest["files"])
    need(not extra, f"not in the manifest: {', '.join(sorted(extra))}")
    files = {name: read_file(folder, name) for name in manifest["files"]}
    for name, data in files.items():
        said = manifest["files"][name]
        need(len(data) == said["bytes"] and sha256(data) == said["sha256"], f"{name} was changed")
    return files


def write(folder: Path, manifest: dict, files: dict[str, bytes]) -> str:
    """Makes the folder, which must be new, and returns the id of the package."""
    manifest = manifest | {"files": {name: {"bytes": len(data), "sha256": sha256(data)}
                                     for name, data in files.items()}}
    check_manifest(manifest)
    data = (json.dumps(manifest, indent=1, ensure_ascii=False) + "\n").encode()
    folder.mkdir(parents=True)
    for name, content in files.items():
        (folder / name).write_bytes(content)
    (folder / MANIFEST).write_bytes(data)
    return sha256(data)
