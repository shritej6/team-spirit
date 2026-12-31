#!/usr/bin/env python3
"""Runs inside the copy: applies a plan, measures, undoes it, and prints facts.
It never decides. usage: trial.py MASTER_PID GROUP:GROUP:...  (as root)
"""
import hashlib
import json
import os
import socket
import ssl
import subprocess
import sys
from http.client import HTTPException, HTTPResponse

import shield
from nginx import Refused, Server
from probe import NEW, NoAnswer, accepted, chosen

HELD = 8
CLIENT_CONFIG = """openssl_conf = main
[main]
providers = providers
ssl_conf = ssl
[providers]
default = active
new = new
[active]
activate = 1
[new]
activate = 1
module = {module}
[ssl]
system_default = tls
[tls]
Groups = {group}
"""


class Client:
    """One TLS connection that stays open and is never replaced."""

    def __init__(self, address):
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # our own loopback
        self.socket = context.wrap_socket(socket.create_connection(address, 5),
                                          server_hostname="localhost")

    def fetch(self):
        self.socket.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        answer = HTTPResponse(self.socket)
        answer.begin()
        body = answer.read()
        return f"{answer.status} {hashlib.sha256(body).hexdigest()}"


def still_working(clients, expected):
    good = 0
    for client in clients:
        try:
            good += client.fetch() == expected
        except (OSError, HTTPException):
            pass
    return good


def as_new_client(server, address):
    """A complete quantum-safe request, in its own process with its own settings."""
    config = server.home / "client.cnf"
    config.write_text(CLIENT_CONFIG.format(module=server.home / "oqsprovider.so", group=NEW))
    done = subprocess.run([sys.executable, __file__, "fetch", *map(str, address)], text=True,
                          capture_output=True, env={**os.environ, "OPENSSL_CONF": str(config)})
    return done.stdout.strip() or done.stderr.strip().splitlines()[-1]


def look(server, address):
    return {"chosen": chosen(address), "accepted": accepted(address),
            "processes": server.processes()}


def measure(server, groups):
    address = shield.tls_ports(server)[0][0]
    clients = [Client(address) for _ in range(HELD)]
    answer = Client(address).fetch()
    facts = {"held_connections": still_working(clients, answer),
             "before": {**look(server, address), "openssl": server.openssl(), "answer": answer}}
    facts["paused_us"] = shield.apply(server, groups)["paused_us"]
    facts["during"] = {
        **look(server, address), "held_ok": still_working(clients, answer),
        "new_client": as_new_client(server, address), "old_client": Client(address).fetch()}
    shield.undo(server)
    facts["after"] = {**look(server, address), "held_ok": still_working(clients, answer)}
    return facts


def main():
    if sys.argv[1] == "fetch":
        print(Client((sys.argv[2], int(sys.argv[3]))).fetch())
        return
    try:
        facts = measure(Server(int(sys.argv[1])), sys.argv[2].split(":"))
    except (Refused, NoAnswer, OSError, HTTPException) as error:
        facts = {"error": str(error)}
    print(json.dumps(facts))


if __name__ == "__main__":
    main()
