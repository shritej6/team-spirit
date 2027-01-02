"""Why some answers differ from Google's published ones. Needs PyMatching.

usage: python3 -m chip.explain weights FOLDER    with pymatching 2.4.0
       python3 -m chip.explain old SHOTS FOLDER  with pymatching 0.7.0, Python 3.9

A decoder looks for the likeliest set of errors that explains the detectors that fired.
Each error has a weight, and a lower total weight means a likelier explanation.

weights: for each shot on which NVIDIA's server and Google differ, compares the
total weight of the best explanation for each answer. Equal weights are a tie.
old: decodes the first SHOTS shots as PyMatching did in 2022, which by default
looked only at the 30 nearest detectors, and again without that shortcut.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path

from . import dataset

TIE = 1e-6  # a smaller difference between two weights is rounding


def weights(folder: Path) -> dict[tuple[tuple[int, ...], bool], float]:
    """The weight of each different edge. Errors that look alike are joined into one.

    Its chance is the chance that an odd number of them happens: an even number cancels out."""
    chances: dict[tuple[tuple[int, ...], bool], float] = {}
    for error in dataset.edges((folder / "circuit_detector_error_model.dem").read_text()):
        key = error.detectors, error.flips
        old = chances.get(key, 0.0)
        chances[key] = old * (1 - error.chance) + error.chance * (1 - old)
    return {key: math.log((1 - chance) / chance) for key, chance in chances.items()}


def bits(shot: dataset.Shot, *more: int) -> list[int]:
    """The detectors as a list of numbers, with `more` values after them."""
    return [*map(int, shot.detectors), *more]


def forced(folder: Path):
    """A graph with one more detector, which fires when the logical value flips.

    So its best match is the best explanation for a chosen answer."""
    import pymatching
    graph, extra = pymatching.Matching(), dataset.detector_count(folder)
    for (detectors, flips), weight in weights(folder).items():
        if len(detectors) == 2 and flips:
            raise ValueError("this method needs every flip at the edge of the chip")
        if len(detectors) == 2:
            graph.add_edge(*detectors, weight=weight)
        elif flips:
            graph.add_edge(detectors[0], extra, weight=weight)
        else:
            graph.add_boundary_edge(detectors[0], weight=weight)
    return graph


def explain_weights(folder: Path) -> dict[str, object]:
    """For each answer that differs: which of the two has the likelier explanation."""
    from .compare import answers
    from .server import Client, Server, program
    recorded, theirs = dataset.shots(folder), dataset.published(folder)
    with tempfile.TemporaryDirectory() as work:
        dataset.prepare(folder, Path(work), "shots")
        with Server(program(), Path(work) / "config.yaml", Path(work) / "log") as server:
            ours = answers(Client(server.port), recorded)
    graph, gaps = forced(folder), []
    for shot, mine, published in zip(recorded, ours, theirs):
        if mine != published:
            weight = [graph.decode(bits(shot, flip), return_weight=True)[1] for flip in (0, 1)]
            gaps.append(weight[published] - weight[mine])
    return {"recording": folder.name, "differ": len(gaps),
            "nvidia_server_likelier": sum(gap > TIE for gap in gaps),
            "ties": sum(abs(gap) <= TIE for gap in gaps),
            "published_likelier": sum(gap < -TIE for gap in gaps),
            "smallest_weight_difference": round(min(gaps, default=0), 6)}


def explain_old(folder: Path, count: int) -> dict[str, object]:
    """How many answers of old PyMatching differ from the published ones, with and without the shortcut."""
    import pymatching
    edge = dataset.detector_count(folder)
    best: dict[tuple[int, int], tuple[float, bool]] = {}
    for (detectors, flips), weight in weights(folder).items():
        ends = (detectors[0], detectors[1] if len(detectors) == 2 else edge)
        # Of two edges between the same ends, only the likelier one is kept.
        best[ends] = min(best.get(ends, (math.inf, False)), (weight, flips))
    graph = pymatching.Matching()
    for ends, (weight, flips) in best.items():
        graph.add_edge(*ends, weight=weight, fault_ids={0} if flips else set())
    graph.set_boundary_nodes({edge})
    recorded, theirs = dataset.shots(folder)[:count], dataset.published(folder)

    def differ(neighbours: int | None) -> int:
        return sum(int(graph.decode(bits(shot, 0), num_neighbours=neighbours)[0]) != answer
                   for shot, answer in zip(recorded, theirs))

    return {"recording": folder.name, "shots": len(recorded),
            "differ_with_30_neighbours": differ(30), "differ_with_all": differ(None)}


if __name__ == "__main__":
    if sys.argv[1] == "weights":
        print(json.dumps(explain_weights(Path(sys.argv[2]))))
    else:
        print(json.dumps(explain_old(Path(sys.argv[3]), int(sys.argv[2]))))
