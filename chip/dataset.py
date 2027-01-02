"""Google's recorded surface code experiments, as files that decoders can use.

The data is https://doi.org/10.5281/zenodo.6804040 (CC BY 4.0): one folder for
each experiment, 50,000 shots of a real chip in each. A surface code keeps one logical
value in many qubits. A shot is one run: which detectors (alarms) fired, and whether
the logical value flipped.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

PUBLISHED = "obs_flips_predicted_by_pymatching.01"


@dataclass(frozen=True)
class Shot:
    """One recorded run of the chip."""

    detectors: str  # one 0 or 1 for each detector
    flipped: int  # what happened to the logical value

    @property
    def line(self) -> str:
        """The shot as one line of text, which `parse` reads back."""
        return f"{self.detectors} {self.flipped}"

    @classmethod
    def parse(cls, line: str) -> Shot:
        found = re.fullmatch(r"([01]+) ([01])", line.strip())
        if not found:
            raise ValueError(f"not a recorded shot: {line!r}")
        return cls(found[1], int(found[2]))


@dataclass(frozen=True)
class Edge:
    """One possible error: its chance, one or two detectors, and if it flips."""

    chance: float
    detectors: tuple[int, ...]
    flips: bool


def _answers(path: Path) -> list[int]:
    """One 0 or 1 for each shot."""
    lines = path.read_text().split()
    if set(lines) - {"0", "1"}:
        raise ValueError(f"{path.name} holds more than one answer for a shot")
    return list(map(int, lines))


def detector_count(folder: Path) -> int:
    """How many detectors each shot of this recording has."""
    text = (folder / "properties.yml").read_text()
    found = re.search(r"^circuit_detectors: (\d+)$", text, re.M)
    if not found:
        raise ValueError("properties.yml does not say how many detectors there are")
    return int(found[1])


def shots(folder: Path) -> list[Shot]:
    """Reads every recorded shot, in order. Raises ValueError when the files do not fit together."""
    count = detector_count(folder)
    size = (count + 7) // 8  # each shot starts at a new byte
    data = (folder / "detection_events.b8").read_bytes()
    flips = _answers(folder / "obs_flips_actual.01")
    if len(data) != size * len(flips):
        raise ValueError(f"{len(data)} bytes of detectors for {len(flips)} shots")
    found = []
    for number, flipped in enumerate(flips):
        packed = int.from_bytes(data[number * size:(number + 1) * size], "little")
        if packed >> count:
            raise ValueError(f"shot {number} has more than {count} detectors")
        # The lowest bit is detector 0, and our text begins with it.
        found.append(Shot(f"{packed:0{count}b}"[::-1], flipped))
    return found


def published(folder: Path) -> list[int]:
    """What Google's own run of the PyMatching decoder predicted."""
    return _answers(folder / PUBLISHED)


def edges(model: str) -> list[Edge]:
    """The errors of a Stim model. One that fires more than two detectors comes
    with a suggested split, each part of which counts as an error of its own."""
    found = []
    for line in filter(None, (line.split("#")[0].strip() for line in model.splitlines())):
        if re.match(r"(detector|logical_observable)\b", line):
            continue
        error = re.fullmatch(r"error\(([^)]+)\) (.+)", line)
        if not error:
            raise ValueError(f"cannot read this part of the model: {line!r}")
        for part in error[2].split("^"):
            targets = part.split()
            seen = tuple(sorted(int(t[1:]) for t in targets if t[0] == "D"))
            known = {"L0", *(f"D{d}" for d in seen)}
            if not 1 <= len(seen) <= 2 or len(set(targets)) != len(targets) or set(targets) - known:
                raise ValueError(f"an error that matching cannot use: {part.strip()!r}")
            found.append(Edge(float(error[1]), seen, "L0" in targets))
    return found


def server_config(errors: list[Edge], detectors: int) -> str:
    """The decoding server's YAML: NVIDIA's PyMatching plugin, on the CPU.

    H says which errors fire each detector, O which errors flip the logical value, and D
    which measurements make each detector. We send detectors, so D is one for one.
    In each list, -1 ends a row."""
    rows: list[list[int]] = [[] for _ in range(detectors)]
    for column, error in enumerate(errors):
        for detector in error.detectors:
            rows[detector].append(column)

    def sparse(matrix: list[list[int]]) -> str:
        return json.dumps([number for row in matrix for number in (*row, -1)])

    flips = [column for column, error in enumerate(errors) if error.flips]
    return f"""decoders:
  - id: 0
    type: pymatching
    block_size: {len(errors)}
    syndrome_size: {detectors}
    H_sparse: {sparse(rows)}
    O_sparse: {sparse([flips])}
    D_sparse: {sparse([[number] for number in range(detectors)])}
    decoder_custom_args:
      error_rate_vec: {json.dumps([error.chance for error in errors])}
      merge_strategy: independent
"""


def table(recorded: list[Shot]) -> tuple[list[Shot], list[str]]:
    """The different shots, in the order they first came, and each one's share."""
    seen = Counter(recorded)  # keeps the order in which they came
    return list(seen), [str(Fraction(n, len(recorded))) for n in seen.values()]


def prepare(folder: Path, out: Path, name: str) -> None:
    """Writes what a run needs: config.yaml for the server, models.json (the table of DRAW) for the
    engine, records.txt (every shot) for the checker, and outcomes.txt (the different ones)."""
    recorded = shots(folder)
    different, shares = table(recorded)
    model = (folder / "circuit_detector_error_model.dem").read_text()
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.yaml").write_text(server_config(edges(model), detector_count(folder)))
    (out / "models.json").write_text(json.dumps({name: {"one_of": shares}}) + "\n")
    (out / "records.txt").write_text("".join(f"{shot.line}\n" for shot in recorded))
    (out / "outcomes.txt").write_text("".join(f"{shot.line}\n" for shot in different))
