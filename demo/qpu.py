"""The requests of /dev/qpu0, as docs/INTERFACES.md describes them."""

import os
import struct

GATES = ["H", "X", "Y", "Z", "S", "T", "CX"]


class Qpu:
    """The register is the device's, so two programs that open it share it."""

    def __init__(self, path="/dev/qpu0"):
        self._file = os.open(path, os.O_RDWR)

    def _ask(self, what, n1=0, n2=0, n3=0, text=""):
        data = text.encode()
        os.write(self._file, struct.pack("<5I", what, n1, n2, n3, len(data)) + data)
        return os.read(self._file, 4096).decode()

    def reset(self, qubits):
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
        self._ask(5, int(passed), text=note)
