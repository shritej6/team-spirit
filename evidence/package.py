"""The form of a package: its manifest, its files, and its id.

The id is the SHA-256 of manifest.json. The manifest holds the SHA-256 of every other
file, so one id covers the whole package.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from checker.ledger import fraction, no_repeated_keys

from .level import INCONSISTENT, LADDER

OLD, FORMAT = "evidence 1", "evidence 2"     # the second also says where it comes from
MANIFEST, RECORDS, MODELS, STEPS = "manifest.json", "records.jsonl", "models.json", "steps.json"
MACS_OWN = ".DS_Store"      # a Mac makes it in any folder that is opened. Never read, and no part of a package
KNOWN = {RECORDS, MODELS, STEPS}
MOST_BYTES = 64 * 2**20
FIELDS = {OLD: {"format", "run", "code", "totals", "files", "checks"}}
FIELDS[FORMAT] = FIELDS[OLD] | {"origin", "level", "limits"}
ORIGIN = {"kind", "commit", "engine", "virtax", "hardware", "at_once"}
KINDS = ("live", "recorded", "simulated")
HARDWARE = {"cpus": int, "memory_gib": int, "nested": bool}
RUN = {"program": str, "title": str, "where": str, "link": (str, type(None)), "ended_well": bool}
TOTALS = ("failed", "passed", "unknown")
LINK = re.compile(r"https://github\.com/[\w./-]+")
GIT_ID = re.compile(r"[0-9a-f]{40}")
VERSION = re.compile(r"\d+\.\d+\.\d+")
SHA256 = re.compile(r"[0-9a-f]{64}")
STATES = {"passed", "failed", "not done"}
VARIES = "varies"           # only a repeat can find this, and only format 2 can say it


class Unsound(ValueError):
    """The package is not what it says, or not a package."""


class NotSupported(Unsound):
    """A format that this program does not know. It may be a good package."""


def need(condition: object, problem: str) -> None:
    """Raises Unsound with `problem` unless the condition holds."""
    if not condition:
        raise Unsound(problem)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(data: bytes, name: str) -> object:
    """Reads JSON in which no name comes twice. Raises Unsound when it cannot be read."""
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=no_repeated_keys)
    except (ValueError, RecursionError) as error:
        raise Unsound(f"{name} cannot be read: {error}") from None


def read_file(folder: Path, name: str) -> bytes:
    """Reads one file of a package. Refuses a link, which could lead out of the folder, and a file that is too large."""
    path = folder / name
    need(path.is_file() and not path.is_symlink(), f"{name} is missing, or is not a file")
    need(path.stat().st_size <= MOST_BYTES, f"{name} is larger than {MOST_BYTES} bytes")
    return path.read_bytes()


def check_manifest(manifest: object) -> None:
    """Checks the fields and their kinds. Refuses whatever is not in the format."""
    need(isinstance(manifest, dict) and isinstance(manifest.get("format"), str), "the manifest names no format")
    fields = FIELDS.get(manifest["format"])
    if fields is None:
        raise NotSupported(f"the format {manifest['format'][:40]!r} is not one of: {', '.join(FIELDS)}")
    need(set(manifest) == fields, f"the manifest needs exactly these fields: {', '.join(sorted(fields))}")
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
    if manifest["format"] == FORMAT:
        _check_origin(manifest)
        _check_said(manifest)


def _check_origin(manifest: dict) -> None:
    """Where the run comes from. What the run did not note is null, and never left out."""
    origin = manifest["origin"]
    need(isinstance(origin, dict) and set(origin) == ORIGIN, f"origin needs: {', '.join(sorted(ORIGIN))}")
    need(origin["kind"] in KINDS, f"origin.kind is not one of: {', '.join(KINDS)}")
    for name, form in (("commit", GIT_ID), ("engine", GIT_ID), ("virtax", VERSION)):
        need(origin[name] is None or isinstance(origin[name], str) and form.fullmatch(origin[name]),
             f"origin.{name} is not a version")
    need(manifest["code"] is None or origin["commit"], "code without origin.commit")
    hardware = origin["hardware"]
    need(isinstance(hardware, dict) and set(hardware) == set(HARDWARE), f"origin.hardware needs: {', '.join(HARDWARE)}")
    for name, kind in HARDWARE.items():
        need(hardware[name] is None or type(hardware[name]) is kind and (kind is bool or hardware[name] > 0),
             f"origin.hardware.{name} has the wrong kind of value")
    at_once = origin["at_once"]
    need(at_once is None or type(at_once) is int and at_once > 0, "origin.at_once is not a number above 0")


def _check_said(manifest: dict) -> None:
    """What only format 2 says: the limits of the run, and the level that its maker reached."""
    limits = manifest["limits"]
    need(isinstance(limits, list) and limits and all(isinstance(one, str) and one.strip() for one in limits),
         "limits needs at least one sentence")
    levels = (*LADDER, INCONSISTENT)        # the last when its own maker found a difference
    need(manifest["level"] in levels, f"the level is not one of: {', '.join(levels)}")


def _check_named(manifest: dict) -> None:
    """The three lists of the manifest: the code that was tested, the files, and the checks."""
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
        isinstance(check, dict) and set(check) == {"state", "why"} and isinstance(check["why"], str)
        and (check["state"] in STATES or check["state"] == VARIES and name == "repeated"
             and manifest["format"] == FORMAT)
        for name, check in checks.items()), "checks is not a list of checks")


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
    """Every file by its name. Raises Unsound when one is missing, changed, or not in the manifest."""
    found = {path.name for path in folder.iterdir()
             if path.name != MACS_OWN or path.is_symlink() or not path.is_file()} - {MANIFEST}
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
    folder.mkdir(parents=True)      # fails when it exists, so no package is overwritten
    for name, content in files.items():
        (folder / name).write_bytes(content)
    (folder / MANIFEST).write_bytes(data)
    return sha256(data)
