"""A data set of IBM measurement records: the original, and a form for the engine.

One folder holds both files. `original.json` is what IBM's software returned,
with what was sent. `normalised.json` is calculated from it alone, and names it
by its SHA-256. `load` calculates it again and refuses any difference.

This is not the format of Google's detector records (chip/dataset.py): a line
here is the classical bits of one shot, and holds no known right answer.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .circuits import BY_NAME

PHYSICAL, SIMULATED = "physical", "simulated"
PROVIDERS = {PHYSICAL: "IBM Quantum Platform", SIMULATED: "Qiskit local testing mode, on this computer"}
ORIGINAL, NORMALISED = "original.json", "normalised.json"
# IBM writes the bits of a shot from the last to the first. We turn them round.
IBM_ORDER = "the last classical bit first, c[0] last"
OUR_ORDER = "c[0] first"
# Names of backends that are no real chip, and what must never be published.
NOT_A_CHIP = re.compile(r"fake|aer|mock|simulator", re.I)
PRIVATE = re.compile(r"crn:|\bBearer\b|[\w.+-]+@[\w-]+\.\w+|/Users/|/home/", re.I)


class DataError(Exception):
    """The data set is not what it says it is."""


def reference(job_id: str) -> str:
    """A fingerprint of the job's id, which is safe to publish.

    Whoever has the id can compare it. Nobody can get the id back from it."""
    return "sha256:" + hashlib.sha256(job_id.encode()).hexdigest()


def _source_problems(data: dict) -> list[str]:
    """What contradicts the word `physical` or `simulated` in the rest of the data."""
    source, job, name = data["source"], data["job"], data["backend"]["name"]
    if source not in PROVIDERS:
        return [f"the source is {source!r}, not physical or simulated"]
    found = []
    if data["provider"] != PROVIDERS[source]:
        found.append(f"{source} data cannot come from {data['provider']!r}")
    if source == SIMULATED:
        if job["reference"] is not None or job["quantum_seconds"]:
            found.append("simulated data has a job or used time of a quantum computer")
        if not NOT_A_CHIP.search(name):
            found.append(f"simulated data names {name!r}, which looks like a real computer")
        return found
    if NOT_A_CHIP.search(name):
        found.append(f"{name!r} is a simulator, so its data is not physical")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(job["reference"])):
        found.append("physical data has no job")
    if job["quantum_seconds"] is not None and not job["quantum_seconds"] > 0:
        found.append("physical data used no time of a quantum computer")
    return found


def _circuit_problems(circuit: dict, shots: int) -> list[str]:
    """What is wrong with one circuit: its text, its shots, its counts, or its number of bits."""
    name, known = circuit["name"], BY_NAME.get(circuit["name"])
    if not known or circuit["qasm"] != known.qasm:
        return [f"{name}: not the circuit that we send"]
    seen, counts = circuit["shots_in_order"].split(" "), circuit["counts"]
    found = []
    if sum(counts.values()) != shots:
        found.append(f"{name}: the counts add to {sum(counts.values())}, not to {shots} shots")
    if len(seen) != shots:
        found.append(f"{name}: {len(seen)} shots in order, not {shots}")
    if Counter(seen) != Counter(counts) or not all(counts.values()):
        found.append(f"{name}: the counts are not those of the shots in order")
    if not all(re.fullmatch(f"[01]{{{known.bits}}}", bits) for bits in {*seen, *counts}):
        found.append(f"{name}: an outcome does not have {known.bits} bits")
    return found


def _order_problems(data: dict) -> list[str]:
    """Whether the bits seem to be turned round.

    The repetition circuit should give 00111 in IBM's order. Were the bits the other way
    round, 11100 would be the more common one."""
    for circuit in data["circuits"]:
        counts = circuit["counts"]
        if circuit["name"] == "repetition" and counts.get("11100", 0) > counts.get("00111", 0):
            return ["repetition: the bits seem to be in the reverse order"]
    return []


def problems(data: dict) -> list[str]:
    """All that is wrong with an original."""
    try:
        if data["format"] != "ibm original 1" or data["bit_order"] != IBM_ORDER:
            return ["not an original of this format and order of bits"]
        found = _source_problems(data)
        names = [circuit["name"] for circuit in data["circuits"]]
        if sorted(names) != sorted(BY_NAME):
            found.append(f"the circuits are {names}")
        for circuit in data["circuits"]:
            found += _circuit_problems(circuit, data["shots"])
        found += _order_problems(data)
    except (KeyError, TypeError, AttributeError) as error:
        return [f"a field is missing or has another type: {error!r}"]
    if PRIVATE.search(json.dumps(data)):
        found.append("it holds what looks like an account, an address or a folder of a person")
    return found


def _normal_circuit(number: int, circuit: dict) -> dict:
    """The different outcomes, in the order in which they first came.

    The bits are turned round, and each outcome names the count that it was made from."""
    seen = circuit["shots_in_order"].split(" ")
    first: dict[str, int] = {}
    for shot, bits in enumerate(seen):
        first.setdefault(bits, shot)
    return {"name": circuit["name"], "outcomes": [{
        "outcome": bits[::-1], "count": circuit["counts"][bits],
        "share": str(Fraction(circuit["counts"][bits], len(seen))), "first_shot": shot,
        "from": f"{ORIGINAL}#/circuits/{number}/counts/{bits}",
    } for bits, shot in first.items()]}


def normalise(raw: bytes) -> dict:
    """The normalised form, from the bytes of the original alone."""
    data = json.loads(raw)
    return {
        "format": "ibm normalised 1", "source": data["source"], "backend": data["backend"]["name"],
        "shots": data["shots"], "bit_order": OUR_ORDER,
        "original": {"file": ORIGINAL, "sha256": hashlib.sha256(raw).hexdigest()},
        "circuits": [_normal_circuit(*pair) for pair in enumerate(data["circuits"])],
    }


def save(data: dict, folder: Path) -> None:
    """Writes both files. Refuses data with a problem, and never replaces physical data."""
    found = problems(data)
    if found:
        raise DataError("; ".join(found))
    if (folder / ORIGINAL).exists() and json.loads((folder / ORIGINAL).read_text())["source"] == PHYSICAL:
        raise DataError(f"{folder} already holds physical data, which is not replaced")
    folder.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=1) + "\n").encode()
    (folder / ORIGINAL).write_bytes(raw)
    (folder / NORMALISED).write_text(json.dumps(normalise(raw), indent=1) + "\n")


def load(folder: Path) -> tuple[dict, dict]:
    """The original and the normalised form, both checked. Raises DataError when one is not sound."""
    try:
        raw = (folder / ORIGINAL).read_bytes()
        data, normal = json.loads(raw), json.loads((folder / NORMALISED).read_text())
    except (OSError, ValueError) as error:
        raise DataError(f"cannot read {folder}: {error}") from error
    found = problems(data)
    if found:
        raise DataError("; ".join(found))
    if normal != normalise(raw):
        raise DataError(f"{NORMALISED} does not follow from {ORIGINAL}")
    return data, normal


def lines(circuit: dict) -> list[str]:
    """Every shot of a circuit of an original, in order, c[0] first."""
    return [bits[::-1] for bits in circuit["shots_in_order"].split(" ")]
