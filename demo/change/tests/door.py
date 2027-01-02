"""Does an open connection of a customer live on when Virtax's ingress program is killed?

On Virtax as it is, with no change under way. It decides what a trial may promise when it
kills that program. One machine is reached in two ways: by a public port, and by a host (a
name with a certificate), where the ingress program reads each request itself. In each way
one connection stays in use while the program is killed, several times.

usage: door.py FILE IMAGE     writes FILE, and prints it. Exit code 0 when it could be seen.
       door.py ask ADDRESS PORT [NAME]     (for itself: the customer. NAME: with TLS)
"""
import argparse
import http.client
import json
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import place  # noqa: E402

KILLS, NAME = 5, "door.example.test"
LOST = (OSError, http.client.HTTPException, ValueError)


class Line(http.client.HTTPConnection):
    """A connection to one address. With a name it speaks TLS and asks for that name."""

    def __init__(self, address, port, name):
        super().__init__(name or address, port, timeout=10)
        self.address, self.name = address, name

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), 10)
        if self.name:
            context = ssl.create_default_context()
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
            self.sock = context.wrap_socket(self.sock, server_hostname=self.name)


def ask(address, port, name=None):
    """Asks again and again. Prints a line for each answer, and for each loss."""
    number = 0
    while True:
        line, number = Line(address, int(port), name), number + 1
        try:
            line.connect()
            while True:
                line.request("GET", "/who")
                answer = line.getresponse()
                text = answer.read()
                if answer.status != 200:
                    raise ValueError(f"status {answer.status}")
                json.loads(text)
                print(json.dumps({"c": number, "t": time.monotonic()}), flush=True)
                time.sleep(0.02)
        except LOST as error:
            print(json.dumps({"c": number, "t": time.monotonic(), "lost": f"{type(error).__name__} {error}"}), flush=True)
            line.close()
            time.sleep(0.05)


class Door(place.OneServer):
    """The one machine, and its two ways in."""
    extra = ()                         # what else was made, in the order in which it can go

    def clean(self):
        """Also the host, its certificate and the secrets, which a trial does not have."""
        for words in self.extra:
            self.vx(*words)
        self.extra = ()
        return super().clean()

    def certificate(self):
        """One that we sign ourselves, as Virtax wants it: two secrets."""
        with tempfile.TemporaryDirectory() as folder:
            key, paper = Path(folder, "key"), Path(folder, "paper")
            place.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days",
                       "2", "-subj", f"/CN={NAME}", "-addext", f"subjectAltName=DNS:{NAME}", "-keyout", str(key), "-out", str(paper)])
            store = json.loads(self.vx("secret", "store", "create", "--name", "door", "--json"))["id"]
            for what, file in (("paper", paper), ("key", key)):
                subprocess.run([self.name, "secret", "set", f"{store}/{what}"], input=file.read_bytes(), check=True, timeout=60)
        self.extra = (*(("secret", "remove", f"{store}/{what}") for what in ("paper", "key")), ("secret", "store", "remove", store))
        paper = json.loads(self.vx("certificate", "import", f"{store}/paper", f"{store}/key", "--json"))["id"]
        self.extra = (("certificate", "remove", paper), *self.extra)
        return paper

    def machine(self):
        disk = self.create("disk", "copy", self.base, "--name", "door")["id"]
        self.vx("disk", "wait", disk)
        network = self.create("network", "create", "--name", "door")["id"]
        return self.create("machine", "create", disk, "--name", "door", "--memory", "256M", "--net", f"eth0={network}", "--wait",
                        "--", "python3", "-u", "-c", self.book, "d")["id"]

    def ways(self, machine):
        """The words for the customer of each way in."""
        port = self.create("port", "allocate", "ports", "tcp", "--to", f"{machine}:eth0:{place.PORT}")
        address = port["address"].partition("/")[0]
        paper = self.certificate()
        host = self.ask("host", "create", NAME, "--to", f"{machine}:{place.PORT}", "--certificate", paper)["id"]
        self.extra = (("host", "remove", host), *self.extra)
        return {"public port": [address, str(port["port"])], "host": [address, "443", NAME]}


def notes(file):
    return [json.loads(line) for line in file.read_text().splitlines(keepends=True) if line.endswith("\n")]


def until(file, good, seconds):
    """Waits until the notes of the customer are as wanted. Whether they were."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if any(map(good, notes(file))):
            return True
        time.sleep(0.05)
    return False


def watch(door, words, folder):
    """What one customer sees of several kills."""
    file = Path(folder, words[1])
    with file.open("w") as out:
        customer = subprocess.Popen([*door.client, sys.executable, "-B", str(Path(__file__).resolve()), "ask", *words], stdout=out)
    rows = []
    try:
        for _ in range(KILLS if until(file, lambda one: "lost" not in one, 60) else 0):
            before = [one for one in notes(file) if "lost" not in one][-1]["c"]
            killed = time.monotonic()
            door.hit_ingress(0)
            time.sleep(6)                     # systemd starts it again after 2 s
            after = [one for one in notes(file) if one["t"] > killed]
            lost = next((one["lost"] for one in after if "lost" in one and one["c"] == before), None)
            good = [killed, *(one["t"] for one in after if "lost" not in one), time.monotonic()]
            rows.append({"connection_lived": lost is None and any(one["c"] == before for one in after), "lost": lost,
                         "longest_wait_s": round(max(b - a for a, b in zip(good, good[1:], strict=False)), 2)})
            until(file, lambda one: "lost" not in one and one["t"] > time.monotonic() - 1, 30)
    finally:
        door.stop_outside(customer)
    return rows


def main(file, image):
    door, found = Door(argparse.Namespace(book=HERE / "small_book.py", image=image)), {}
    door.prepare()
    door.name_of_trial, door.before = "door", door.listed()
    try:
        with tempfile.TemporaryDirectory() as folder:
            for way, words in door.ways(door.machine()).items():
                found[way] = watch(door, words, folder)
    finally:
        print(f"new, and still there: {door.clean() or 'nothing'}")
    Path(file).write_text(json.dumps(found, indent=1) + "\n")
    print(json.dumps(found))
    return 0 if found and all(len(rows) == KILLS for rows in found.values()) else 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["ask"]:
        ask(*sys.argv[2:])
    elif len(sys.argv) != 3:
        sys.exit(__doc__[__doc__.index("usage:"):])
    sys.exit(main(*sys.argv[1:]))
