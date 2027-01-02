"""A small data set for the tests. Its numbers are made up, and its names say so (ibm_test, fake_test)."""

from collections import Counter

from ibm import record
from ibm.circuits import CIRCUITS

SHOTS = {  # in IBM's order: the last classical bit first
    "bell": "00 11 11 01 00 11 00 10",
    "ghz": "000 111 111 011 000 111 000 000",
    "repetition": "00111 00111 01110 00111 00001 10011 00111 11100",
}


def made_up(source: str = record.SIMULATED) -> dict:
    physical = source == record.PHYSICAL
    return {
        "format": "ibm original 1", "source": source, "provider": record.PROVIDERS[source],
        "backend": {"name": "ibm_test" if physical else "fake_test", "version": "0", "qubits": 5},
        "job": {"reference": record.reference("made up") if physical else None, "primitive": "Sampler V2",
                "mode": "job", "times": {}, "quantum_seconds": 7 if physical else 0},
        "collected": "2027-01-01T00:00:00+00:00", "shots": 8, "options": {}, "versions": {},
        "bit_order": record.IBM_ORDER,
        "circuits": [{"name": c.name, "qasm": c.qasm, "compiled": "", "physical_qubits": [],
                      "counts": dict(Counter(SHOTS[c.name].split())), "shots_in_order": SHOTS[c.name]}
                     for c in CIRCUITS],
    }
