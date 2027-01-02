#!/usr/bin/env python3
"""Reproduce NVIDIA cudaq-qec issue 1010 on a CPU, without Virtax.

A decoder reads the check results of a quantum error correction code, round by round,
and says whether the stored value must be corrected. One run of the experiment is a
shot. A sliding-window decoder keeps only the latest rounds, and should start each shot
with an empty window. After a FINAL round, clear_corrections() leaves the last rounds of
the old shot in it, so the next shot is decoded with them. reset_decoder() empties it,
and is our control. All errors are simulated. README.md says how to run this.

Exit code: 0 reproduced, 1 not reproduced, 2 the experiment itself is broken.
"""
import argparse
import json
import os
import platform
import random
import sys
from importlib.metadata import version

os.environ.setdefault("CUDAQ_LOG_LEVEL", "error")  # one warning per bad shot

ROUNDS = 8   # (8 - window 5) % step 3 == 0: every round reaches a window
CHECKS = 4   # parity checks of a 5-qubit repetition code
CLEAN = [[0] * CHECKS for _ in range(ROUNDS)]
DIRTY = CLEAN[:-1] + [[1, 0, 0, 0]]  # one flip, in the last round
BUG, CONTROL = "clear_corrections", "reset_decoder"


def make_decoder(p):
    """The decoder of NVIDIA's own tests for this window, built with the public API. `p` is
    the chance of each error."""
    import cudaq_qec as qec

    def phase(name, faults, h_rows):
        entry = qec.PhaseSpecEntry()
        entry.id = qec.SeamId(name)
        spec = qec.DemChunkSpec()
        spec.num_faults, spec.H_sparse = faults, h_rows
        spec.O_sparse, spec.error_rates = [0, -1], [p] * faults
        entry.spec = spec
        return entry

    def link(a, b):
        c = qec.PhaseConnection()
        c.from_phase, c.to_phase = qec.SeamId(a), qec.SeamId(b)
        return c

    # Each row is one check: the numbers of the faults that change it, and -1 as its end.
    rows = [0, 1, 5, -1, 1, 2, 6, -1, 2, 3, 7, -1, 3, 4, 8, -1]
    last = [0, 1, -1, 1, 2, -1, 2, 3, -1, 3, 4, -1]
    model = qec.DemChunksSpec()
    model.phases = [phase("init", 9, rows), phase("bulk", 9, rows),
                    phase("final", 5, last)]
    model.connections = [link("init", "bulk"), link("bulk", "bulk"),
                         link("bulk", "final")]
    seam = qec.SeamConnection()
    seam.from_seam = qec.seam_name.next_round
    seam.to_seam = qec.seam_name.prev_round
    model.seam, model.num_rounds = seam, 5
    node = qec.TaskGraphNodeConfig()
    node.id, node.kind, node.dem = "window", "sliding_window", model
    node.decoder_type = "single_error_lut"
    node.node_params = {"window_size": 5, "step_size": 3,
                        "start_guard": 1, "end_guard": 1}
    return qec.DecodingTaskGraph.from_topology([node])


def decode(decoder, shot):
    """Gives one shot to the decoder. Returns 1 if the logical value must be flipped, or 0."""
    import cudaq_qec as qec
    for i, record in enumerate(shot):
        kind = qec.round_type.FINAL if i == len(shot) - 1 else qec.round_type.BULK
        decoder.enqueue_syndrome(bytes(record), kind)
    return int(decoder.get_obs_corrections()[0])


def two_shots(between):
    """The answers to a shot with one flip and then to a clean shot, in one decoder. `between`
    is the call made between them. The right answers are 1 and 0."""
    decoder = make_decoder(0.02)
    first = decode(decoder, DIRTY)
    getattr(decoder, between)()
    return first, decode(decoder, CLEAN)


def sample_shot(rng, p):
    """One shot with random errors: its check results for each round, and whether the logical
    value really flipped. The last round has no measurement errors."""
    before, shot, logical = [0] * CHECKS, [], 0
    for r in range(ROUNDS):
        data = [int(rng.random() < p) for _ in range(CHECKS + 1)]
        meas = [int(r < ROUNDS - 1 and rng.random() < p) for _ in range(CHECKS)]
        shot.append([data[i] ^ data[i + 1] ^ meas[i] ^ before[i]
                     for i in range(CHECKS)])
        before = meas
        logical ^= data[0]
    return shot, logical


def random_shots(between, p, shots, seed):
    """Gives the same random shots to the decoder under test and to the control, and counts
    where the two differ and where each is wrong."""
    rng = random.Random(seed)
    tested, control = make_decoder(p), make_decoder(p)
    out = {"p": p, "shots": shots, "seed": seed, "answers_differ": 0,
           "logical_errors_tested": 0, "logical_errors_control": 0}
    for _ in range(shots):
        shot, truth = sample_shot(rng, p)
        a, b = decode(tested, shot), decode(control, shot)
        getattr(tested, between)()
        getattr(control, CONTROL)()
        out["answers_differ"] += a != b
        out["logical_errors_tested"] += a != truth
        out["logical_errors_control"] += b != truth
    return out


def verdict(tested, control):
    """0 reproduced, 1 not reproduced, 2 the experiment itself is broken."""
    if control != (1, 0) or tested[0] != 1:
        return 2
    return 0 if tested[1] == 1 else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--between", choices=[BUG, CONTROL], default=BUG,
                    help="call made between shots; reset_decoder must not reproduce")
    ap.add_argument("--shots", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", help="write the raw results here as JSON")
    args = ap.parse_args()

    tested, control = two_shots(args.between), two_shots(CONTROL)
    code = verdict(tested, control)
    print(f"clean second shot after {args.between}(): {tested[1]} (right answer: 0)")
    print(f"clean second shot after {CONTROL}(): {control[1]} (control)")
    rates = [random_shots(args.between, p, args.shots, args.seed)
             for p in (0.001, 0.005, 0.01, 0.02)] if args.shots else []
    for r in rates:
        print(f"p={r['p']}: {r['answers_differ']} of {r['shots']} answers changed; "
              f"wrong {r['logical_errors_tested']} vs {r['logical_errors_control']} control")
    print(["REPRODUCED", "NOT REPRODUCED", "BROKEN EXPERIMENT"][code])
    if args.out:
        result = {"issue": "https://github.com/NVIDIA/cudaq-qec/issues/1010",
                  "cudaq_qec": version("cudaq-qec-cu12"), "machine": platform.machine(),
                  "python": platform.python_version(), "gpu": False, "virtax": False,
                  "between": args.between, "two_shots": {"tested": tested, "control": control},
                  "random_shots": rates, "exit_code": code}
        with open(args.out, "w") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
