#!/usr/bin/env python3
"""Switches a running nginx to quantum-safe key exchange, and back.

usage: shield.py status|apply|undo --pid MASTER_PID
The replies follow docs/INTERFACES.md, section 5.
"""
import argparse
import json
import os
import sys
import time

from nginx import BUILD, Refused, Server
from probe import NEW, NoAnswer, accepted, chosen


def tls_ports(server):
    """The listening addresses that speak TLS 1.3, and the ones that do not."""
    speaking, silent = [], []
    for address in server.listening():
        try:
            chosen(address)
            speaking.append(address)
        except NoAnswer:
            silent.append(address)
    if not speaking:
        raise Refused("no listening port speaks TLS 1.3")
    return speaking, silent


def uses_new(server, ports):
    """Which way new connections go. Several tries, because workers share them."""
    tries = max(8, 4 * len(server.processes()))
    try:
        seen = {chosen(port) for port in ports for _ in range(tries)}
    except NoAnswer as error:
        raise Refused(f"check failed: {error}") from error
    if NEW in seen and len(seen) > 1:
        raise Refused(f"new connections disagree: {sorted(seen)}")
    return seen == {NEW}


def widened(ports):
    """The new group, then exactly the groups the server accepts today."""
    lists = {tuple(g for g in accepted(port) if g != NEW) for port in ports}
    if len(lists) != 1:
        raise Refused("the listening ports accept different groups")
    return [NEW, *lists.pop()]


def status(server, _groups=None):
    ports, silent = tls_ports(server)
    return {"state": "new" if uses_new(server, ports) else "old",
            "openssl": server.openssl(), "connections": server.connections(),
            "ports": [p for _, p in ports], "ports_without_tls13": [p for _, p in silent]}


def apply(server, groups=None):
    ports, _ = tls_ports(server)
    if uses_new(server, ports) and not server.missing():
        if groups and groups != server.groups():
            raise Refused("nginx is already upgraded, with other groups")
        return {"state": "new", "groups": server.groups(), "paused_us": []}
    before = widened(ports)
    server.prepare(groups or before)
    try:
        paused = server.attach()
        server.set_mode(1)
        if not uses_new(server, ports):
            raise Refused("new connections still use the old key exchange")
        if sorted(widened(ports)) != sorted(server.groups()):
            raise Refused("the server does not accept the planned groups")
    except BaseException:
        server.set_mode(0)
        server.clean()
        raise
    return {"state": "new", "groups": server.groups(), "paused_us": paused}


def undo(server, _groups=None):
    server.set_mode(0)
    if uses_new(server, tls_ports(server)[0]):
        raise Refused("new connections still use the new key exchange")
    return {"state": "old"}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["status", "apply", "undo"])
    parser.add_argument("--pid", type=int, required=True, help="nginx master process")
    parser.add_argument("--groups", help="exact list, instead of adding one group")
    parser.add_argument("--build", default=BUILD, help=argparse.SUPPRESS)
    args = parser.parse_args()
    begin = time.monotonic()
    try:
        if os.geteuid():
            raise Refused("run as root: looking into nginx needs it")
        command = {"status": status, "apply": apply, "undo": undo}[args.command]
        reply = command(Server(args.pid, args.build), args.groups and args.groups.split(":"))
    except Refused as error:
        print(json.dumps({"error": str(error)}))
        return 1
    reply["took_ms"] = round((time.monotonic() - begin) * 1000, 1)
    print(json.dumps(reply))
    return 0


if __name__ == "__main__":
    sys.exit(main())
