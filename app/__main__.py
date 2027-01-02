"""python3 -m app [--runs FOLDER] [--driver PATH_TO_QPU_KO [--second SERVER]]

Serves Mission Control to browsers on this computer only. Without --driver it shows the
runs in the folder, which needs neither Virtax nor Linux. With --driver it also starts
new runs and opens a terminal in a failed machine. With --second too, it can cut the
power of that server."""

from __future__ import annotations

import argparse
import json
import logging
import secrets
import sqlite3
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .cluster import ROOT, servers
from .programs import PROGRAMS
from .runs import NotAllowed, Runs
from .tested import tests

STATIC = Path(__file__).resolve().parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/draw.js": ("draw.js", "text/javascript"), "/closing.js": ("closing.js", "text/javascript"),
         "/terminal.js": ("terminal.js", "text/javascript"), "/report.js": ("report.js", "text/javascript"), "/tested.js": ("tested.js", "text/javascript"),
         "/steps.js": ("steps.js", "text/javascript"), "/story.js": ("story.js", "text/javascript"),
         "/compare.js": ("compare.js", "text/javascript"), "/guide.js": ("guide.js", "text/javascript"), "/menu.js": ("menu.js", "text/javascript"),
         "/style.css": ("style.css", "text/css")}
MOST_BYTES = 4096  # of one request's body


class App(ThreadingHTTPServer):
    """The server, its runs, and the key that a request to change something must carry."""
    daemon_threads = True

    def __init__(self, port: int, runs: Runs) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.runs = runs
        self.key = secrets.token_urlsafe(24)  # only a page this app gave has it
        port = self.server_address[1]
        # A browser sends the name that it opened. Any other name than these is refused.
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}


class Handler(BaseHTTPRequestHandler):
    """Answers one request. GET only reads. POST starts a run, runs a command in a machine or cuts the power."""
    server: App

    def do_GET(self) -> None:
        if not self._ours():
            return
        if self.path in FILES:
            name, kind = FILES[self.path]
            body = (STATIC / name).read_text().replace("{{key}}", self.server.key)
            self._send(HTTPStatus.OK, body.encode(), kind)
        elif self.path == "/api/runs":
            runs = self.server.runs
            self._json({"runs": runs.names(), "active": runs.active(), "can_start": bool(runs.module), "second": runs.second,
                        "programs": {key: {"title": program.title, "question": program.question, "steps": program.steps,
                                           "futures": program.futures, "main": program.main}
                                     for key, program in PROGRAMS.items() if not program.recorded}})
        elif self.path == "/api/tests":
            self._try(tests)
        elif self.path == "/api/servers":
            self._json(servers() if self.server.runs.module else [])
        elif self.path.startswith("/api/compare/"):
            self._try(lambda: self.server.runs.compare(self.path.removeprefix("/api/compare/")))
        elif self.path.startswith("/api/report/"):
            name, _, world = unquote(self.path.removeprefix("/api/report/")).partition("/")
            self._try(lambda: self.server.runs.report(name, world))
        elif self.path.startswith("/api/runs/"):
            self._try(lambda: self.server.runs.show(self.path.removeprefix("/api/runs/")))
        else:
            self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        """Needs the key from our page. Another site can send a request here, but cannot read the key."""
        if not self._ours():
            return
        if not secrets.compare_digest(self.headers.get("X-Key", "").encode(), self.server.key.encode()):
            self._json({"error": "not from this app's page"}, HTTPStatus.FORBIDDEN)
            return
        runs = self.server.runs
        match self.path:
            case "/api/runs":
                self._try(lambda: {"name": runs.start(*self._asked(program=str, worlds=int, parallel=int))})
            case "/api/inside":
                self._try(lambda: runs.inside(*self._asked(run=str, world=str, command=str, folder=str)))
            case "/api/cut":
                self._try(runs.cut)
            case _:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def _asked(self, **kinds: type) -> list[object]:
        """The named values from the request's JSON, each changed to its type. NotAllowed when that fails."""
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MOST_BYTES:
                raise ValueError("size")
            asked = json.loads(self.rfile.read(size))
            return [kind(asked[name]) for name, kind in kinds.items()]
        except (ValueError, KeyError, TypeError) as error:
            raise NotAllowed("the request cannot be read") from error

    def _ours(self) -> bool:
        """False, and the refusal is sent, when the request names another host. So a site
        whose own name leads to this computer cannot read the runs."""
        if self.headers.get("Host") in self.server.hosts:
            return True
        self._json({"error": "wrong host"}, HTTPStatus.FORBIDDEN)
        return False

    def _try(self, do) -> None:
        """Sends what `do` gives. What the app does not allow is 400, a damaged run is 500."""
        try:
            self._json(do())
        except NotAllowed as error:
            self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except (sqlite3.Error, OSError, ValueError, KeyError) as error:
            logging.getLogger("app").exception("no answer for %s", self.path)
            self._json({"error": f"this run is damaged: {error}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _json(self, value: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(status, json.dumps(value).encode(), "application/json")

    def _send(self, status: HTTPStatus, body: bytes, kind: str) -> None:
        self.send_response(status)
        for name, value in (("Content-Type", f"{kind}; charset=utf-8"),
                            ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"),
                            ("X-Content-Type-Options", "nosniff")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *words: object) -> None:
        """Each request goes to the debug log, which is off, and not to the terminal."""
        logging.getLogger("app").debug(format, *words)


def main() -> None:
    parser = argparse.ArgumentParser(prog="app", description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "results/app")
    parser.add_argument("--driver", type=Path, help="qpu.ko: lets the app start runs")
    parser.add_argument("--second", help="the server whose power the page may cut, as worker-1."
                        " Needs SSH to it and sudo there")
    parser.add_argument("--port", type=int, default=7500)
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if options.driver and not options.driver.is_file():
        parser.error(f"there is no driver at {options.driver}")
    module = options.driver.resolve() if options.driver else None
    try:
        runs = Runs(options.runs.resolve(), module, options.second)
    except OSError as error:
        parser.error(f"cannot use the folder {options.runs}: {error.strerror}")
    try:
        app = App(options.port, runs)
    except OSError as error:
        parser.error(f"cannot listen on port {options.port}: {error.strerror}. Choose another with --port")
    print(f"open http://127.0.0.1:{app.server_address[1]}", flush=True)
    try:
        app.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
