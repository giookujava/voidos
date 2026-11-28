#!/usr/bin/python3 -I
"""Drive a QEMU serial console exposed as a UNIX socket.

Logs everything to --log, answers prompts (--respond 'REGEX=>TEXT', each
answered at most --max-answers times) and exits 0 as soon as --until REGEX
matches the output, 1 on timeout or when the VM closes the console.

Secrets passed with --respond are never written to the log.
"""

from __future__ import annotations

import argparse
import re
import socket
import sys
import time


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--socket", required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--respond", action="append", default=[], metavar="REGEX=>TEXT")
    p.add_argument("--max-answers", type=int, default=3)
    p.add_argument("--until", required=True)
    p.add_argument("--timeout", type=float, default=900)
    a = p.parse_args(argv)

    rules = []
    for r in a.respond:
        pattern, _, text = r.partition("=>")
        rules.append([re.compile(pattern.encode(), re.I), text.encode() + b"\r", 0])
    until = re.compile(a.until.encode())

    deadline = time.monotonic() + a.timeout
    sock = None
    while sock is None and time.monotonic() < deadline:
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.connect(a.socket)
        except OSError:
            sock = None
            time.sleep(0.5)
    if sock is None:
        print("serial-driver: could not connect", file=sys.stderr)
        return 1
    sock.settimeout(1.0)

    buf = b""
    with open(a.log, "ab") as log:
        while time.monotonic() < deadline:
            try:
                data = sock.recv(4096)
            except socket.timeout:
                data = b""
            except OSError:
                break
            if data == b"" and sock.fileno() < 0:
                break
            if data:
                log.write(data)
                log.flush()
                buf = (buf + data)[-8192:]
            if until.search(buf):
                return 0
            tail = buf[-300:]
            for rule in rules:
                if rule[2] < a.max_answers and rule[0].search(tail):
                    time.sleep(0.5)
                    sock.sendall(rule[1])
                    rule[2] += 1
                    log.write(b"\n[serial-driver: answered prompt]\n")
                    buf = b""
                    break
    return 1


if __name__ == "__main__":
    sys.exit(main())
