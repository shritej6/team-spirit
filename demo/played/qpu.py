"""The same class as demo/qpu.py, for a program that the checker repeats without
Virtax: it asks the checker, over stdin and stdout, as checker/README.md says.
The processes of a program share both, so only one may ask at a time."""

import json
import os


class Qpu:
    """Only `draw` and `verdict`: the other requests cannot be played here."""

    def _ask(self, **request):
        os.write(1, json.dumps(request).encode() + b"\n")
        if request["cmd"] == "VERDICT":
            return None
        line = b""
        # Byte by byte: what is read too far would be lost to the next process.
        while not line.endswith(b"\n"):
            byte = os.read(0, 1)
            if not byte:
                raise EOFError("the checker has gone")
            line += byte
        reply = json.loads(line)
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply

    def draw(self, model):
        return self._ask(cmd="DRAW", model=model)["errors"]

    def verdict(self, passed, note):
        self._ask(cmd="VERDICT", result="pass" if passed else "fail", note=note)
