"""A private nginx and a load client, for the shield tests.

Each test starts its own nginx, in a new folder and on a free port. It needs
root, because the shield does."""
import json
import os
import random
import shutil
import signal as signals
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SHIELD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SHIELD))
from nginx import HOME, Refused, Server  # noqa: E402

# Two server names, because a name can move a connection to other TLS settings. The two
# keepalive limits are high, so that nginx itself never closes a connection during a test.
CONFIG = """
user www-data; worker_processes {workers}; pid {home}/pid; error_log {home}/error.log notice;
events {{ worker_connections 1000; }}
http {{
  access_log off; keepalive_timeout 600s; keepalive_requests 100000000;
  ssl_protocols {protocols}; {extra}
  server {{ listen 127.0.0.1:{port} ssl; server_name a.test; root {home}/a.test;
           ssl_certificate {home}/a.crt; ssl_certificate_key {home}/a.private; }}
  server {{ listen 127.0.0.1:{port} ssl; server_name b.test; root {home}/b.test;
           ssl_certificate {home}/b.crt; ssl_certificate_key {home}/b.private; }}
}}
"""


class Nginx:
    """One running nginx with two server names, each with its own certificate and page."""

    def __init__(self, workers=2, protocols="TLSv1.2 TLSv1.3", extra="", env=None):
        self.home, self.port = Path(tempfile.mkdtemp(prefix="shield-")), free_port()
        self.home.chmod(0o755)
        self.count = workers
        for i, name in enumerate("ab"):
            (self.home / f"{name}.test").mkdir()
            (self.home / f"{name}.test/index.html").write_text("hello")
            (self.home / f"{name}.test/body").write_bytes(random.Random(i).randbytes(65536))
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt",
                            "ec_paramgen_curve:P-256", "-nodes", "-days", "2", "-subj",
                            f"/CN={name}.test", "-keyout", self.home / f"{name}.private",
                            "-out", self.home / f"{name}.crt"], check=True, capture_output=True)
        self.config = self.home / "nginx.conf"
        self.config.write_text(CONFIG.format(home=self.home, port=self.port, workers=workers,
                                             protocols=protocols, extra=extra))
        self.start(env)

    def start(self, env=None):
        """Starts nginx, and waits until every worker is there."""
        subprocess.run(["nginx", "-c", self.config], check=True, env={**os.environ, **(env or {})})
        wait_for(lambda: (self.home / "pid").exists() and (self.home / "pid").read_text().strip())
        self.pid = int((self.home / "pid").read_text())
        wait_for(lambda: len(self.workers()) == self.count)

    def workers(self):
        """The process numbers of the workers, or none when nginx has ended."""
        try:
            return Server(self.pid).processes()[1:]
        except Refused:
            return []

    def signal(self, name):
        os.kill(self.pid, getattr(signals, f"SIG{name}"))

    def log(self):
        return (self.home / "error.log").read_text()

    def running(self):
        """False once it has ended, even if nobody has collected it yet."""
        try:
            stat = Path(f"/proc/{self.pid}/stat").read_text()
        except (FileNotFoundError, ProcessLookupError):
            return False
        return stat.rpartition(")")[2].split()[0] != "Z"

    def end(self, signal="TERM"):
        self.signal(signal)
        wait_for(lambda: not self.running())

    def close(self):
        """Ends nginx, and removes its files and those of the shield for it."""
        if self.running():
            self.end()
        for left in HOME.glob(f"{self.pid}-*"):
            shutil.rmtree(left)
        shutil.rmtree(self.home)

    def shield(self, command, *more):
        """Runs shield.py the way a person does. Returns (exit code, reply)."""
        done = subprocess.run(["python3", SHIELD / "shield.py", command, "--pid", str(self.pid),
                               *more], capture_output=True, text=True)
        if not done.stdout:
            raise AssertionError(done.stderr)
        return done.returncode, json.loads(done.stdout)


class Load:
    """The load client of load.go, as a process: old connections in use, and new ones
    of every kind being opened. `churn` is how many at a time, for each kind."""

    def __init__(self, nginx, old=50, churn=2):
        self.process = subprocess.Popen(
            [SHIELD / "build/load", "-addr", f"127.0.0.1:{nginx.port}", "-old", str(old),
             "-churn", str(churn), nginx.home], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        if self.process.stdout.readline() != "ready\n":
            raise AssertionError("load client did not start")

    def stop(self):
        """Ends the load and returns what the client saw."""
        return json.loads(self.process.communicate()[0])


def free_port():
    """A port that nothing uses now. Linux picks it."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(ready, seconds=10):
    """Waits until ready() is true. Raises AssertionError after this time."""
    until = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > until:
            raise AssertionError("timed out")
        time.sleep(0.005)
