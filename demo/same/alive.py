"""What only a running machine has: a random marker in the memory of a process,
the requests its server has answered, its processes, and its open connections.
Measured before the machine is saved, and again in every copy."""
import hashlib
import mmap
import os
import secrets
import subprocess
import time
from pathlib import Path

ACCESS_LOG = Path("/var/log/nginx/access.log")
NOTE = Path("/var/lib/same-note")
BLOCK = 4096
BEFORE = "written before the save"


def short_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def process(pid):
    """Its number and when it started. None when it has ended."""
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
    except (FileNotFoundError, ProcessLookupError):
        return None
    return None if fields[0] in "ZX" else f"{pid} started at {fields[19]}"


def server_ends(port):
    """The server's socket of each connection to `port`, by the client's port."""
    ends = {}
    for row in Path("/proc/net/tcp").read_text().splitlines()[1:]:
        words = row.split()
        here, there = (int(address.split(":")[1], 16) for address in words[1:3])
        if here == port and words[3] == "01":             # an open connection
            ends[there] = int(words[9])
    return ends


class Note:
    """One block on the disk. Read and written past the memory's copy of it, or
    a copy of the machine would see its own memory and not the disk."""

    def __init__(self, path=NOTE):
        self._page = mmap.mmap(-1, BLOCK)
        self._file = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_DIRECT", 0), 0o600)

    def write(self, text):
        self._page[:] = text.encode().ljust(BLOCK, b"\0")
        os.pwritev(self._file, [self._page], 0)
        os.fsync(self._file)

    def read(self):
        os.preadv(self._file, [self._page], 0)
        return self._page[:].rstrip(b"\0").decode()


class Alive:
    def __init__(self, server, customers, lines_before):
        self.server, self.customers, self._lines = server, customers, lines_before
        self.marker = secrets.token_hex(8)                # never written to a file
        self.answered = 1 + len(customers.old)            # Customers asked for the page so often
        self.writes = [BEFORE]
        self.note = Note()
        self.note.write(BEFORE)
        self._processes = server.processes()

    def work(self):
        """A random number of requests on every open connection."""
        for _ in range(3 + secrets.randbelow(20)):
            for client, _ in self.customers.old:
                if client.fetch() != self.customers.page:
                    raise SystemExit("a customer got a wrong answer before the save")
                self.answered += 1
        until = time.monotonic() + 10
        while self.logged() != self.answered:             # nginx notes it after it answers
            if time.monotonic() > until:
                raise SystemExit(f"nginx noted {self.logged()} requests of {self.answered}")
            time.sleep(0.05)
        if any(None in connection for connection in self.connections()):
            raise SystemExit("a connection is not open before the save")

    def logged(self):
        return lines() - self._lines

    def connections(self):
        """Both ends of each customer's connection. A new one has other sockets."""
        ends = server_ends(self.customers.address[1])
        found = []
        for client, _ in self.customers.old:
            port = client.socket.getsockname()[1]
            found.append((port, os.fstat(client.socket.fileno()).st_ino, ends.get(port)))
        return found

    def look(self):
        connections = self.connections()
        return {"marker": self.marker,
                "kernel": short_hash(Path("/proc/sys/kernel/random/boot_id").read_text()),
                "answered": self.answered, "noted_by_nginx": self.logged(),
                "nginx": [process(pid) for pid in self._processes],
                "customers_process": process(os.getpid()),
                "connections": len(connections), "sockets": short_hash(repr(connections)),
                "writes_in_memory": list(self.writes), "write_on_disk": self.note.read()}

    def write(self, text):
        self.writes.append(text)
        self.note.write(text)


def files_with(text):
    """Files on the machine's disk that hold `text`. Memory is not searched."""
    done = subprocess.run(["find", "/", "-xdev", "-type", "f", "-exec", "grep", "-lF", text, "{}", "+"],
                          capture_output=True, text=True)
    if done.stderr:                       # its exit code also says that grep found nothing
        raise SystemExit(f"the search of the disk failed: {done.stderr[-300:]}")
    return done.stdout.splitlines()


def lines():
    return ACCESS_LOG.read_bytes().count(b"\n")
