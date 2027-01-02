"""Collects the measurement records: from an IBM quantum computer, or a simulator.

python3 -m ibm.collect --dry-run     prints what would be sent, contacts nobody
python3 -m ibm.collect --simulate    runs the circuits here, with the noise of a real chip's snapshot
python3 -m ibm.collect --send        one job on IBM's free plan, and waits for it
python3 -m ibm.collect --fetch       gets the job that --send did not wait for

Nobody can choose the word "physical": `source_of` takes it from the objects of
IBM's software. Exit code 0: done. 1: refused or failed. 3: still in the queue.
This is the only file that needs Qiskit, so it is imported where it is used.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from . import record
from .circuits import CIRCUITS, SHOTS

# https://quantum.cloud.ibm.com/docs/en/guides/estimate-job-run-time
JOB_SECONDS, SHOT_SECONDS = 2.0, 0.00035
PACKAGES = ("qiskit", "qiskit-ibm-runtime", "qiskit-aer")
SEED = 20270101
WAITING = Path.home() / ".cache/team-spirit/ibm-waiting.json"  # has the job's id, so never in the repository


class Refused(Exception):
    """We do not send this, or cannot use what came back."""


@dataclass(frozen=True)
class Sent:
    """What was sent, kept to describe the result with when it comes."""

    job_id: str
    shots: int
    circuits: list[dict]  # name, qasm, compiled, physical_qubits
    options: dict


def estimate(circuits: int, shots: int, shot_seconds: float = SHOT_SECONDS) -> float:
    """Seconds of the quantum computer, with IBM's formula.

    IBM may split a job, so each circuit counts as a part with its own fixed cost."""
    return circuits * (JOB_SECONDS + shots * shot_seconds)


def check_limit(seconds: float, limit: int) -> None:
    """Raises Refused when the estimate is above the limit."""
    if seconds > limit:
        raise Refused(f"an estimated {seconds:.1f} s of quantum time is above the limit of {limit} s")


def plan(shots: int, limit: int) -> dict:
    """What --dry-run prints: everything that would be sent."""
    return {"sends": "nothing: this is a dry run", "jobs": 1, "mode": "job", "primitive": "Sampler V2",
            "shots_each": shots, "estimated_quantum_seconds": round(estimate(len(CIRCUITS), shots), 1),
            "limit_seconds": limit, "free_plan_seconds_in_28_days": 600,
            "circuits": [{**asdict(c), "qasm": c.qasm} for c in CIRCUITS]}


def source_of(backend, job) -> str:
    """Physical only for a finished job of IBM's service on a real processor. Else simulated.

    IBM's `mock` backends answer a dry run with random numbers, so they do not count."""
    from qiskit_ibm_runtime import IBMBackend, RuntimeJobV2
    real = (type(backend) is IBMBackend and type(job) is RuntimeJobV2
            and not backend.is_mock and not backend.configuration().simulator
            and not record.NOT_A_CHIP.search(backend.name) and job.status() == "DONE")
    return record.PHYSICAL if real else record.SIMULATED


def compiled(backend, seed: int = SEED) -> list:
    """Our circuits in the gates and on the qubits of this backend. A fixed seed gives the same result again."""
    from qiskit import qasm2
    from qiskit.transpiler import generate_preset_pass_manager
    manager = generate_preset_pass_manager(backend=backend, optimization_level=3, seed_transpiler=seed)
    return [manager.run(qasm2.loads(circuit.qasm)) for circuit in CIRCUITS]


def submit(backend, shots: int, options: dict) -> tuple[object, Sent]:
    """Sends one job with all circuits. Returns the job, and what was sent."""
    from qiskit import qasm3
    from qiskit_ibm_runtime import SamplerV2
    ready = compiled(backend)
    job = SamplerV2(mode=backend, options=options).run(ready, shots=shots)
    return job, Sent(job.job_id(), shots, [{
        "name": circuit.name, "qasm": circuit.qasm, "compiled": qasm3.dumps(made),
        "physical_qubits": made.layout.final_index_layout(),
    } for circuit, made in zip(CIRCUITS, ready, strict=True)], options)


def original(backend, job, sent: Sent) -> dict:
    """The content of original.json, from what IBM's software returned."""
    source, results = source_of(backend, job), job.result()
    if len(results) != len(sent.circuits):
        raise Refused(f"{len(results)} results for {len(sent.circuits)} circuits")
    metrics = job.metrics()
    usage = metrics.get("usage", {})
    done = usage.get("status") not in (None, "pending")
    return {
        "format": "ibm original 1", "source": source, "provider": record.PROVIDERS[source],
        "backend": {"name": backend.name, "version": str(backend.backend_version), "qubits": backend.num_qubits},
        "job": {"reference": record.reference(job.job_id()) if source == record.PHYSICAL else None,
                "primitive": "Sampler V2", "mode": "job",
                "times": {name: metrics.get("timestamps", {}).get(name) for name in ("created", "running", "finished")},
                "quantum_seconds": usage.get("qpu_charge_time_seconds") if done else None},
        "collected": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "shots": sent.shots, "options": sent.options, "bit_order": record.IBM_ORDER,
        "versions": {"python": platform.python_version(), **{name: version(name) for name in PACKAGES}},
        "circuits": [{**circuit, "counts": result.data.c.get_counts(),
                      "shots_in_order": " ".join(result.data.c.get_bitstrings())}
                     for circuit, result in zip(sent.circuits, results, strict=True)],
    }


def simulate(shots: int, out: Path) -> Path:
    """Runs the circuits on this computer, with the noise of a saved description of `ibm_fez`."""
    from qiskit_ibm_runtime.fake_provider import FakeFez
    backend = FakeFez()
    job, sent = submit(backend, shots, {"simulator": {"seed_simulator": SEED}})
    data = original(backend, job, sent)
    if data["source"] != record.SIMULATED:
        raise Refused("a simulation called itself physical")
    return store(data, out)


def store(data: dict, out: Path) -> Path:
    """Writes the data set. The folder's name says whether it is physical or simulated."""
    folder = out / f"ibm-{data['source']}"
    record.save(data, folder)
    return folder


def connect():
    """Connects to IBM. Raises Refused when no key is saved.

    The key comes from the account that the user saved with IBM's software, or from
    QISKIT_IBM_TOKEN. We never print or store it."""
    from qiskit_ibm_runtime import QiskitRuntimeService
    from qiskit_ibm_runtime.accounts import AccountNotFoundError
    given = {"token": os.environ.get("QISKIT_IBM_TOKEN"), "instance": os.environ.get("QISKIT_IBM_INSTANCE")}
    try:
        return QiskitRuntimeService(plans_preference=["open"], region="us-east",
                                    **{name: value for name, value in given.items() if value})
    except AccountNotFoundError:
        raise Refused("no key is saved on this computer: see ibm/README.md, For the person with the account") from None


def check_account(service, backend, limit: int) -> None:
    """Accepts only the free plan, and only when it has the time left.

    The job is sent to the backend's instance, and the time left is that of the active
    one. So both must be on the free plan."""
    plans = {instance["crn"]: instance["plan"] for instance in service.instances()}
    for used in {service.active_instance(), backend._instance or service.active_instance()}:
        if plans.get(used) != "open":
            raise Refused(f"the plan is {plans.get(used, 'unknown')}, not the free Open Plan: it could cost money")
    usage = service.usage()
    left = usage.get("usage_remaining_seconds")
    if usage.get("usage_limit_reached") or (left is not None and left < limit):
        raise Refused(f"the free plan has {left} s left, the limit of this job is {limit} s")
    print(f"free plan, {'unknown' if left is None else left} s left", file=sys.stderr)


def send(shots: int, limit: int, name: str | None, wait: int, out: Path) -> Path | None:
    """Sends one job and waits for it. Returns the folder, or None when it is still in the queue.

    The limit is checked before any contact, and again with the speed of the chosen chip."""
    if WAITING.exists():
        raise Refused("a job was already sent and not fetched: use --fetch first")
    check_limit(estimate(len(CIRCUITS), shots), limit)
    service = connect()
    backend = service.backend(name) if name else service.least_busy(
        min_num_qubits=max(circuit.bits for circuit in CIRCUITS), simulator=False, operational=True)
    check_account(service, backend, limit)
    # The pause of this chip between two shots, with 0.1 ms more, when that is longer than IBM's usual time.
    shot = max(SHOT_SECONDS, (getattr(backend, "default_rep_delay", None) or 0) + 0.0001)
    seconds = estimate(len(CIRCUITS), shots, shot)
    check_limit(seconds, limit)
    print(f"sending one job to {backend.name}, about {seconds:.1f} s of quantum time", file=sys.stderr)
    job, sent = submit(backend, shots, {"max_execution_time": limit})
    WAITING.parent.mkdir(parents=True, exist_ok=True)
    # Readable for this user only. O_EXCL fails when another job is already noted.
    with open(os.open(WAITING, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump(asdict(sent), file)
    return receive(job, sent, wait, out)


def fetch(wait: int, out: Path) -> Path | None:
    """Waits for the job that an earlier --send left in the queue."""
    if not WAITING.exists():
        raise Refused("no job is waiting to be fetched")
    sent = Sent(**json.loads(WAITING.read_text()))
    return receive(connect().job(sent.job_id), sent, wait, out)


def receive(job, sent: Sent, wait: int, out: Path) -> Path | None:
    """Waits, then stores the result. Returns None when the job is still in the queue."""
    from qiskit_ibm_runtime.exceptions import RuntimeJobTimeoutError
    try:
        job.wait_for_final_state(timeout=wait)
    except RuntimeJobTimeoutError:
        return None
    if job.status() != "DONE":
        WAITING.rename(WAITING.with_suffix(".failed.json"))
        raise Refused(f"the job ended as {job.status()}: {job.error_message()}")
    for _ in range(6):  # IBM adds the used time a little later
        if job.metrics().get("usage", {}).get("status") not in (None, "pending"):
            break
        time.sleep(10)
    data = original(job.backend(), job, sent)
    if data["source"] != record.PHYSICAL:
        raise Refused("the job did not run on a real quantum computer")
    folder = store(data, out)
    WAITING.unlink()
    return folder


def hide(text: str) -> str:
    """Takes out of a message what could be a key, an account or a job."""
    return re.sub(r"crn:\S+|[A-Za-z0-9_\-]{20,}|[\w.+-]+@[\w.-]+", "[hidden]", text)


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    for option in ("--dry-run", "--simulate", "--send", "--fetch"):
        what.add_argument(option, action="store_true")
    parser.add_argument("--shots", type=int, default=SHOTS, help=f"for each circuit (default {SHOTS})")
    parser.add_argument("--limit", type=int, default=60, help="most seconds of quantum time (default 60)")
    parser.add_argument("--backend", help="name of the quantum computer (default: the least busy)")
    parser.add_argument("--wait", type=int, default=1800, help="seconds to wait for the job (default 1800)")
    parser.add_argument("--out", type=Path, default=Path("results"), help="where the folder goes (default results)")
    args = parser.parse_args()
    if min(args.shots, args.limit, args.wait) < 1:
        parser.error("--shots, --limit and --wait must be 1 or more")
    return args


def run(args: argparse.Namespace) -> int:
    """Does what the options ask. Returns the exit code."""
    if args.dry_run:
        check_limit(estimate(len(CIRCUITS), args.shots), args.limit)
        print(json.dumps(plan(args.shots, args.limit), indent=2))
        return 0
    if args.simulate:
        folder = simulate(args.shots, args.out)
    elif args.send:
        folder = send(args.shots, args.limit, args.backend, args.wait, args.out)
    else:
        folder = fetch(args.wait, args.out)
    print(folder or "still in the queue: run --fetch later")
    return 0 if folder else 3


def main() -> int:
    """Runs the command. An error is printed in one line, without what could be private."""
    args = arguments()
    try:
        return run(args)
    except Exception as error:  # a traceback of IBM's software could hold the key
        print(f"stopped: {type(error).__name__}: {hide(str(error))}", file=sys.stderr)
        if WAITING.exists():
            print("a job was sent and is kept: --fetch gets it", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
