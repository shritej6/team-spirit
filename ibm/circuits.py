"""The three small circuits, as the text that is sent, and what their bits mean.

Classical bit n is always the measurement of qubit n.
"""

from __future__ import annotations

from dataclasses import dataclass

SHOTS = 4096


@dataclass(frozen=True)
class Circuit:
    name: str
    bits: int
    body: str
    about: str

    @property
    def qasm(self) -> str:
        """The whole circuit as OpenQASM 2.0, the text that is sent."""
        return (f'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[{self.bits}];\ncreg c[{self.bits}];\n'
                f"{self.body}measure q -> c;\n")


CIRCUITS = (
    Circuit("bell", 2, "h q[0];\ncx q[0],q[1];\n",
            "Two qubits that should always read the same."),
    Circuit("ghz", 3, "h q[0];\ncx q[0],q[1];\ncx q[1],q[2];\n",
            "Three qubits that should always read the same."),
    # q[3] compares the first two copies, q[4] the last two. In a line of five
    # qubits, each comparison is between neighbours.
    Circuit("repetition", 5,
            "x q[0];\nx q[1];\nx q[2];\nbarrier q;\n"
            "cx q[0],q[3];\ncx q[1],q[3];\ncx q[1],q[4];\ncx q[2],q[4];\n",
            "One bit, a 1, kept as three copies (c[0] to c[2]), with two alarms (c[3], c[4])."),
)
BY_NAME = {circuit.name: circuit for circuit in CIRCUITS}
