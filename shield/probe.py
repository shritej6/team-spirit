"""Asks a TLS 1.3 server about its key exchange, without any crypto library.

The answers are in the server's first message, which is not encrypted. The
probe offers valid public keys, reads that one message and hangs up.
"""
import os
import socket
import struct
import sys

NEW = "X25519MLKEM768"
CLASSIC = {"X25519": 0x1D, "P-256": 0x17, "X448": 0x1E, "P-521": 0x19, "P-384": 0x18,
           "ffdhe2048": 0x100, "ffdhe3072": 0x101, "ffdhe4096": 0x102,
           "ffdhe6144": 0x103, "ffdhe8192": 0x104}
GROUPS = {NEW: 0x11EC, **CLASSIC}
NAMES = {number: name for name, number in GROUPS.items()}
RETRY = bytes.fromhex("cf21ad74e59a6111be1d8c021e65b891c2a211167abb8c5e079e09e2c8a8339c")
POINT = b"\x09" + bytes(31)
# An all-zero polynomial vector is a well-formed ML-KEM-768 key (FIPS 203, 7.2).
KEYS = {NEW: bytes(1184) + POINT, "X25519": POINT}


class NoAnswer(Exception):
    """The server does not speak TLS 1.3 on this port, or refused the offer."""


def _sized(data, width=2):
    return len(data).to_bytes(width, "big") + data


def _extension(kind, data):
    return struct.pack(">H", kind) + _sized(data)


def client_hello(name, groups, keys):
    offered = b"".join(struct.pack(">H", GROUPS[g]) for g in groups)
    shares = b"".join(struct.pack(">H", GROUPS[g]) + _sized(KEYS[g]) for g in keys)
    extensions = (
        _extension(0, _sized(b"\x00" + _sized(name.encode())))
        + _extension(10, _sized(offered))
        + _extension(13, _sized(bytes.fromhex("0403050306030807080408050806040105010601")))
        + _extension(43, b"\x02\x03\x04")
        + _extension(51, _sized(shares)))
    body = (b"\x03\x03" + os.urandom(32) + _sized(os.urandom(32), 1)
            + _sized(b"\x13\x01\x13\x02\x13\x03") + b"\x01\x00" + _sized(extensions))
    return b"\x16\x03\x01" + _sized(b"\x01" + _sized(body, 3))


def _read(sock, n):
    data = b""
    while len(data) < n:
        part = sock.recv(n - len(data))
        if not part:
            raise NoAnswer("server closed the connection")
        data += part
    return data


def parse_hello(hello):
    """(group, retry) from a ServerHello. Retry means: accepted, send a key for it."""
    if hello[0] != 2:
        raise NoAnswer("not a ServerHello")
    at = 39 + hello[38] + 3
    end = at + 2 + int.from_bytes(hello[at:at + 2], "big")
    at += 2
    while at < end:
        kind, size = struct.unpack(">HH", hello[at:at + 4])
        if kind == 51:
            number = int.from_bytes(hello[at + 4:at + 6], "big")
            return NAMES.get(number, hex(number)), hello[6:38] == RETRY
        at += 4 + size
    raise NoAnswer("no TLS 1.3 key share")


def ask(address, groups, keys=(), name="localhost", timeout=5):
    """Offers the groups, with keys for some of them. Returns (group, retry)."""
    try:
        with socket.create_connection(address, timeout) as sock:
            sock.sendall(client_hello(name, groups, keys))
            kind, _, size = struct.unpack(">BHH", _read(sock, 5))
            if kind != 22:
                raise NoAnswer("refused")
            return parse_hello(_read(sock, size))
    except (OSError, IndexError, struct.error) as error:
        raise NoAnswer(str(error)) from error


def chosen(address, name="localhost"):
    """What a client that knows both old and new key exchange gets."""
    return ask(address, [NEW, "X25519", "P-256"], [NEW, "X25519"], name)[0]


def accepted(address, name="localhost"):
    """Every group the server accepts, each asked on its own connection."""
    found = []
    for group in GROUPS:
        try:
            found.append(ask(address, [group], name=name)[0])
        except NoAnswer:
            pass
    return found


if __name__ == "__main__":
    server, _, port = sys.argv[1].rpartition(":")
    where = (server.strip("[]"), int(port))
    print(chosen(where, *sys.argv[2:]), "from", ",".join(accepted(where, *sys.argv[2:])))
