"""Minimal Tor control-protocol client (read-only queries).

Implements only what void-status needs: cookie authentication over the
control socket and GETINFO. Spec: https://spec.torproject.org/control-spec/
"""

from __future__ import annotations

import socket
from typing import Dict, Iterable

DEFAULT_SOCKET = "/run/tor/control"
DEFAULT_COOKIE = "/run/tor/control.authcookie"


class TorControlError(Exception):
    pass


class TorControl:
    def __init__(self, socket_path: str = DEFAULT_SOCKET,
                 cookie_path: str = DEFAULT_COOKIE, timeout: float = 5.0):
        self.socket_path = socket_path
        self.cookie_path = cookie_path
        self.timeout = timeout

    def getinfo(self, keys: Iterable[str]) -> Dict[str, str]:
        keys = list(keys)
        try:
            with open(self.cookie_path, "rb") as fh:
                cookie = fh.read()
        except OSError as exc:
            raise TorControlError(f"cannot read control cookie: {exc}") from exc
        if len(cookie) != 32:
            raise TorControlError("unexpected control cookie length")

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.socket_path)
            reader = sock.makefile("rb")
            self._send(sock, f"AUTHENTICATE {cookie.hex()}")
            status, lines = self._read_reply(reader)
            if status != "250":
                raise TorControlError(f"authentication failed: {lines}")
            self._send(sock, "GETINFO " + " ".join(keys))
            status, lines = self._read_reply(reader)
            if status != "250":
                raise TorControlError(f"GETINFO failed: {lines}")
            self._send(sock, "QUIT")
            return parse_getinfo(lines)
        except OSError as exc:
            raise TorControlError(f"control socket error: {exc}") from exc
        finally:
            sock.close()

    @staticmethod
    def _send(sock: socket.socket, line: str) -> None:
        sock.sendall(line.encode("ascii") + b"\r\n")

    @staticmethod
    def _read_reply(reader):
        """Read one (possibly multi-line) reply. Returns (status, lines)."""
        lines = []
        while True:
            raw = reader.readline()
            if not raw:
                raise TorControlError("connection closed by Tor")
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if len(line) < 4:
                raise TorControlError(f"malformed reply line: {line!r}")
            status, sep, rest = line[:3], line[3], line[4:]
            if sep == "+":
                # Data reply: read until a line with a single "."
                data = []
                while True:
                    d = reader.readline().decode("utf-8", "replace").rstrip("\r\n")
                    if d == ".":
                        break
                    data.append(d)
                lines.append(rest + "\n".join(data))
                continue
            lines.append(rest)
            if sep == " ":
                return status, lines


def parse_getinfo(lines) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in lines:
        if "=" in line:
            key, value = line.split("=", 1)
            out[key] = value
    return out


def parse_bootstrap_phase(value: str) -> Dict[str, str]:
    """Parse 'NOTICE BOOTSTRAP PROGRESS=100 TAG=done SUMMARY="Done"'."""
    out: Dict[str, str] = {}
    token = ""
    in_quotes = False
    for ch in value + " ":
        if ch == '"':
            in_quotes = not in_quotes
            continue
        if ch == " " and not in_quotes:
            if "=" in token:
                k, v = token.split("=", 1)
                out[k] = v
            token = ""
            continue
        token += ch
    return out
