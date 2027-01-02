"""One running nginx: its processes, its sockets, and the agent inside it."""
import mmap
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

BUILD = Path(__file__).resolve().parent / "build"
# Not /run: many systems mount it so that no library can be loaded from it.
HOME = Path("/var/lib/qshield")
MAGIC = 0x444C4853
CONTROL = struct.Struct("II248s")          # magic, mode, groups: as in agent.c
PARTS = ("inject", "agent.so", "oqsprovider.so")
LISTEN, ESTABLISHED = "0A", "01"


class Refused(Exception):
    """The request was not carried out. New connections use the old settings."""


def _start_time(pid):
    return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]


def _maps(pid):
    """What the process has in its memory. Empty: it has ended, or is just ending."""
    try:
        return Path(f"/proc/{pid}/maps").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return ""


def _address(text):
    """Decodes ADDRESS:PORT of /proc/net/tcp. Any-address becomes loopback."""
    host, port = text.split(":")
    raw = b"".join(bytes.fromhex(host[i:i + 8])[::-1] for i in range(0, len(host), 8))
    if len(raw) == 4:
        return "127.0.0.1" if not any(raw) else ".".join(map(str, raw)), int(port, 16)
    words = ":".join(raw[i:i + 2].hex() for i in range(0, 16, 2))
    return "::1" if not any(raw) else words, int(port, 16)


def forget_ended():
    """Removes the files of servers that are no longer running."""
    for base in HOME.glob("*-*"):
        pid, _, started = base.name.partition("-")
        try:
            running = _start_time(pid) == started
        except (FileNotFoundError, ProcessLookupError):
            running = False
        if not running:
            shutil.rmtree(base, ignore_errors=True)


class Server:
    def __init__(self, master, build=BUILD):
        self.master, self.build = master, Path(build)
        try:
            if Path(f"/proc/{master}/comm").read_text().strip() != "nginx":
                raise Refused(f"process {master} is not nginx")
            # The start time keeps a reused process number from matching.
            self.base = HOME / f"{master}-{_start_time(master)}"
        except (FileNotFoundError, ProcessLookupError):
            raise Refused(f"no process {master}") from None
        # One numbered directory for each attempt. OpenSSL keeps a provider's
        # file loaded after a refusal, so a file is never replaced in place.
        tried = [int(p.name) for p in self.base.glob("*")]
        self.home = self.base / str(max(tried, default=0))

    @property
    def control(self):
        return self.home / "control"

    def processes(self):
        """Master first: every worker it starts later then has the agent too."""
        children = []                     # Virtax's guest kernel has no /proc/.../children
        for stat in Path("/proc").glob("[0-9]*/stat"):
            try:
                parent = stat.read_text().rpartition(")")[2].split()[1]
            except (FileNotFoundError, ProcessLookupError):
                continue
            if int(parent) == self.master:
                children.append(int(stat.parent.name))
        return [self.master] + sorted(children)

    def openssl(self):
        """Version of the OpenSSL library that this nginx has loaded. After an
        update its name belongs to a newer file, so the mapped one is read: that
        needs more rights than a name, which root in a container can lack."""
        row = re.search(r"^(\w+-\w+) .* (/\S*/libcrypto\.so\.3)( \(deleted\))?$",
                        _maps(self.master), re.M)
        try:
            place = row and (f"map_files/{row[1]}" if row[3] else f"root{row[2]}")
            file = row and Path(f"/proc/{self.master}/{place}").read_bytes()
        except OSError as error:
            raise Refused(f"the OpenSSL file of nginx cannot be read: {error.strerror}") from None
        found = file and re.search(rb"OpenSSL (\d+\.\d+\.\d+) ", file)
        if not found:
            raise Refused("nginx does not use a shared OpenSSL 3")
        return found[1].decode()

    def _with(self, name):
        """Processes that have this file of ours loaded, and those that do not."""
        having, lacking = [], []
        for pid in self.processes():
            maps = _maps(pid)
            if maps:
                (having if f"{self.home}/{name}" in maps else lacking).append(pid)
        return having, lacking

    def missing(self):
        return self._with("agent.so")[1]

    def _control(self):
        """What the control file says, which every process maps read-only. None:
        an upgrade was killed before it had filled the file, so nothing uses it."""
        try:
            data = self.control.read_bytes()
        except FileNotFoundError:
            return None
        filled = len(data) == CONTROL.size and CONTROL.unpack(data)
        return filled if filled and filled[0] == MAGIC else None

    def groups(self):
        control = self._control()
        if not control:
            raise Refused("the control file is damaged")
        return control[2].rstrip(b"\0").decode().split(":")

    def set_mode(self, value):
        """One aligned 4-byte store, seen by every process at once."""
        if not self._control():
            return
        with open(self.control, "r+b") as f, mmap.mmap(f.fileno(), CONTROL.size) as page:
            with memoryview(page) as view, view.cast("I") as words:
                words[1] = value

    def prepare(self, groups):
        """Private copies of the two libraries, and a control file set to old."""
        text = ":".join(groups).encode()
        if self._with("agent.so")[0]:
            if self.groups() != list(groups):
                raise Refused("nginx already runs the agent with other groups")
            return
        if len(text) > 247:
            raise Refused("the list of groups is too long")
        for name in PARTS:
            if not (self.build / name).exists():
                raise Refused(f"{name} is not built, run scripts/build-shield.sh")
        forget_ended()
        self.home = self.base / str(int(self.home.name) + 1)
        self.home.mkdir(parents=True, mode=0o755)
        for name in PARTS[1:]:
            shutil.copy(self.build / name, self.home / name)
            (self.home / name).chmod(0o755)
        self.control.write_bytes(CONTROL.pack(MAGIC, 0, text))
        self.control.chmod(0o644)
        done = self._inject("check")
        if done.returncode:
            self.clean()
            raise Refused(done.stderr.strip().removeprefix("refused: ")
                          or "the files crash when loaded")

    def _inject(self, target):
        return subprocess.run([self.build / "inject", target, self.home / "agent.so", self.control,
                               self.home / "oqsprovider.so"], capture_output=True, text=True)

    def clean(self):
        """Removes this attempt's files when no process has them loaded."""
        if not self._with("")[0]:
            shutil.rmtree(self.home, ignore_errors=True)

    def attach(self):
        """Puts the agent in every process that lacks it. Changes no connection."""
        paused = []
        for _ in range(5):                # workers can change while we work
            todo = self.missing()
            if not todo:
                return paused
            for pid in todo:
                done = self._inject(str(pid))
                if done.returncode == 0:
                    paused.append(int(done.stdout.split()[1]))
                elif pid == self.master or _maps(pid):    # a worker that ended needs nothing
                    raise Refused(f"process {pid}: {done.stderr.strip()}")
        raise Refused("nginx keeps replacing its workers")

    def _sockets(self):
        """(local address, state) of each TCP socket that nginx holds."""
        held, rows = set(), []
        for pid in self.processes():
            try:
                files = list(Path(f"/proc/{pid}/fd").iterdir())
            except (FileNotFoundError, ProcessLookupError):
                if pid == self.master:
                    raise Refused("nginx has ended") from None
                continue                  # a worker that ended while we looked
            for fd in files:
                try:
                    held.add(os.readlink(fd))
                except (FileNotFoundError, ProcessLookupError):
                    pass
        for table in ("tcp", "tcp6"):
            try:
                text = Path(f"/proc/{self.master}/net/{table}").read_text()
            except (FileNotFoundError, ProcessLookupError):
                continue                  # tcp6: this computer has no IPv6
            rows += [r.split() for r in text.splitlines()[1:]]
        return [(_address(r[1]), r[3]) for r in rows if f"socket:[{r[9]}]" in held]

    def listening(self):
        return sorted({a for a, state in self._sockets() if state == LISTEN})

    def connections(self):
        """Open client connections on the ports nginx listens on."""
        sockets = self._sockets()
        ports = {a[1] for a, state in sockets if state == LISTEN}
        return sum(state == ESTABLISHED and a[1] in ports for a, state in sockets)
