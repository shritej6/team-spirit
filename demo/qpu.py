"""The quantum device of a machine, for programs in Python. It is simulated. The class
sends the requests of /dev/qpu0, as docs/INTERFACES.md describes them. Each request
waits for its answer, and the machine can be copied during this wait."""

import os
import struct

GATES = ["H", "X", "Y", "Z", "S", "T", "CX"]


class Qpu:
    """The register is the device's, so two programs that open it share it."""

    def __init__(self, path="/dev/qpu0"):
        self._file = os.open(path, os.O_RDWR)

    def _ask(self, what, n1=0, n2=0, n3=0, text=""):
        """One request: five numbers and a text. Returns the answer as text."""
        data = text.encode()
        os.write(self._file, struct.pack("<5I", what, n1, n2, n3, len(data)) + data)
        return os.read(self._file, 4096).decode()

    def reset(self, qubits):
        """Sets up a register of so many qubits, all 0."""
        self._ask(1, qubits)

    def gate(self, name, *qubits):
        self._ask(2, GATES.index(name), *qubits)

    def measure(self, qubit):
        return int(self._ask(3, qubit))

    def draw(self, model):
        """The numbers of the errors that happen, by the named error model."""
        text = self._ask(4, text=model)
        return [] if text == "none" else [int(number) for number in text.split(",")]

    def verdict(self, passed, note):
        """Says whether this world passed, with a short note. Nothing can be asked after it."""
        self._ask(5, int(passed), text=note)
