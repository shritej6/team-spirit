#!/usr/bin/env python3
"""Stands in for NVIDIA's decoding server. Says 1 when detector 0 fired.

It needs two requests for each correction, as a decoder that is still at work.
The variable FAKE names a planted fault.
"""

import os
import socket
import struct
import sys

from chip.server import CORRECTIONS, ENQUEUE, HEADER, NOT_READY, REPLY, RESET

FAULT = os.environ.get("FAKE", "")


def main() -> None:
    if FAULT == "crash":
        sys.exit("planted: cannot start")
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    print(f"QEC_DECODING_SERVER_READY port={server.getsockname()[1]} transport=udp", flush=True)
    answer, early, first = 0, 2, True
    while True:
        request, client = server.recvfrom(65536)
        _, function, size, number, _ = HEADER.unpack_from(request)
        payload, status, body = request[HEADER.size:], 0, b""
        assert len(payload) == size
        if function == RESET and not (FAULT == "no reset" and not first):
            answer, early, first = 0, 2, False
        elif function == ENQUEUE:
            count = struct.unpack_from("<Q", payload, 24)[0]
            assert len(payload) == 32 + (count + 7) // 8
            answer ^= payload[32] & 1
        elif function == CORRECTIONS:
            early -= 1
            if FAULT == "error":
                status = 3
            elif FAULT == "never ready" or early > 0:
                status = NOT_READY
            else:
                body = bytes([answer ^ (FAULT == "wrong")])
        size = len(body) + (FAULT == "short" and function == CORRECTIONS)
        number += FAULT == "old reply"
        if FAULT != "silent":
            server.sendto(HEADER.pack(REPLY, status, size, number, 0) + body, client)


if __name__ == "__main__":
    main()
