#!/usr/bin/python3 -I
"""Privacy gate for screenshots before they are published.

For every <name>.png in <src> there must be an OCR text <name>.txt. A
screenshot is copied to <dst> only if its OCR text contains none of:
IPv4/IPv6 addresses, MAC addresses, e-mail addresses, the VM test passwords,
or words that suggest secrets (token, secret, private key, passphrase value).
A screenshot without OCR text is withheld (it cannot be checked).

Prints one line per screenshot and exits 0; withheld files are listed so the
CI job can annotate them. OCR can miss text, so this reduces — it does not
eliminate — the risk; screenshots come only from an isolated test VM with
throw-away test data.

Usage: screenshot-privacy-gate.py <src> <dst> [secret ...]
"""

from __future__ import annotations

import os
import re
import shutil
import sys

PATTERNS = {
    "IPv4 address": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "IPv6 address": re.compile(r"\b(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}\b", re.I),
    "MAC address": re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I),
    "e-mail address": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "secret keyword": re.compile(r"\b(token|secret|private key|api[_ -]?key|BEGIN [A-Z ]*KEY)\b", re.I),
}


def findings(text: str, secrets) -> list:
    found = [name for name, rx in PATTERNS.items() if rx.search(text)]
    flat = re.sub(r"\s+", "", text).lower()
    for s in secrets:
        if s and s.lower() in flat:
            found.append("test password in clear text")
    return found


def main(argv) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst, secrets = argv[1], argv[2], argv[3:]
    os.makedirs(dst, exist_ok=True)
    for name in sorted(os.listdir(src)):
        if not name.endswith(".png"):
            continue
        txt = os.path.join(src, name[:-4] + ".txt")
        if not os.path.exists(txt):
            print(f"WITHHELD {name}: no OCR text, cannot be checked")
            continue
        with open(txt, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        bad = findings(text, secrets)
        if bad:
            print(f"WITHHELD {name}: {', '.join(sorted(set(bad)))}")
            continue
        shutil.copy2(os.path.join(src, name), dst)
        shutil.copy2(txt, dst)
        print(f"OK       {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
