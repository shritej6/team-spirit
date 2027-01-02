"""What does only a running machine have? A random marker in the memory of a process,
the count of requests that its server has answered, its processes, and its open
connections. mission.py notes them before the machine is saved, and again in every
copy. If they are equal, the copies began as the same running machine."""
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
    # Fields 3 and 22 of proc(5): the state, and the start in clock ticks since the boot.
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
    """The facts of one running nginx and its customers, in this machine."""

    def __init__(self, server, customers, lines_before):
        self.server, self.customers, self._lines = server, customers, lines_before
        self.marker = secrets.token_hex(8)                # never written to a file
        self.answered = 1                                 # Customers asked for the page once
        self.writes = [BEFORE]
        self.note = Note()
        self.note.write(BEFORE)
        self._processes = server.processes()

    def work(self):
        """A random number of requests on every open connection."""
        for _ in range(3 + secrets.randbelow(20)):
            for client in self.customers.old:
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
        """How many requests nginx has written to its log since this program began."""
        return lines() - self._lines

    def connections(self):
        """Both ends of each customer's connection. A new one has other sockets."""
        ends = server_ends(self.customers.address[1])
        found = []
        for client in self.customers.old:
            port = client.socket.getsockname()[1]
            found.append((port, os.fstat(client.socket.fileno()).st_ino, ends.get(port)))
        return found

    def look(self):
        """All facts at this moment. Long ones are hashes."""
        connections = self.connections()
        return {"marker": self.marker,
                "kernel": short_hash(Path("/proc/sys/kernel/random/boot_id").read_text()),
                "answered": self.answered, "noted_by_nginx": self.logged(),
                "nginx": [process(pid) for pid in self._processes],
                "customers_process": process(os.getpid()),
                "connections": len(connections), "sockets": short_hash(repr(connections)),
                "writes_in_memory": list(self.writes), "write_on_disk": self.note.read()}

    def write(self, text):
        """Writes the text in memory and on the disk. No other copy may ever find it."""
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
    """The number of lines in nginx's access log: one for each request."""
    return ACCESS_LOG.read_bytes().count(b"\n")
