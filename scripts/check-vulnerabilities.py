#!/usr/bin/python3 -I
"""Dependency vulnerability scan for a VOID OS image.

Compares the packages installed in the image (dpkg status file) with the
Debian Security Tracker data (https://security-tracker.debian.org/tracker/data/json).

Usage:
  check-vulnerabilities.py <dpkg-status> <tracker.json> <suite> <report.md>

Classification per (source package, CVE) for the given suite:
  MISSING_UPDATE  a fix exists in the suite but the image has an older version
                  -> actionable; exit status 1
  UNFIXED         open in Debian, no fix available yet -> reported, exit 0
  (resolved and installed version >= fixed version -> not reported)

Debian version comparison follows deb-version(7) / Debian Policy 5.6.12.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Dict, List, Tuple

# --------------------------------------------------------------------------- versions

def _order(c: str) -> int:
    if c == "~":
        return -1
    if c.isdigit():
        return 0
    if not c:
        return 0
    if c.isalpha():
        return ord(c)
    return ord(c) + 256


def _cmp_part(a: str, b: str) -> int:
    """Compare upstream_version or debian_revision strings."""
    i = j = 0
    while i < len(a) or j < len(b):
        first_diff = 0
        while (i < len(a) and not a[i].isdigit()) or (j < len(b) and not b[j].isdigit()):
            ac = _order(a[i]) if i < len(a) else 0
            bc = _order(b[j]) if j < len(b) else 0
            if ac != bc:
                return ac - bc
            i += 1
            j += 1
        while i < len(a) and a[i] == "0":
            i += 1
        while j < len(b) and b[j] == "0":
            j += 1
        while i < len(a) and a[i].isdigit() and j < len(b) and b[j].isdigit():
            if not first_diff:
                first_diff = ord(a[i]) - ord(b[j])
            i += 1
            j += 1
        if i < len(a) and a[i].isdigit():
            return 1
        if j < len(b) and b[j].isdigit():
            return -1
        if first_diff:
            return first_diff
    return 0


def _split(version: str) -> Tuple[int, str, str]:
    epoch = 0
    if ":" in version:
        e, version = version.split(":", 1)
        epoch = int(e) if e.isdigit() else 0
    if "-" in version:
        upstream, revision = version.rsplit("-", 1)
    else:
        upstream, revision = version, ""
    return epoch, upstream, revision


def compare_versions(a: str, b: str) -> int:
    """Return <0, 0, >0 like dpkg --compare-versions."""
    ea, ua, ra = _split(a)
    eb, ub, rb = _split(b)
    if ea != eb:
        return ea - eb
    c = _cmp_part(ua, ub)
    if c:
        return c
    return _cmp_part(ra, rb)


# --------------------------------------------------------------------------- inputs

def installed_sources(status_path: str) -> Dict[str, Tuple[str, List[str]]]:
    """Map source package -> (installed source version, [binary packages])."""
    out: Dict[str, Tuple[str, List[str]]] = {}
    current: Dict[str, str] = {}

    def flush():
        status = current.get("Status", "")
        if status.endswith(" installed") and current.get("Package"):
            binary = current["Package"]
            version = current.get("Version", "")
            source = current.get("Source", binary)
            m = re.match(r"^(\S+)\s+\((\S+)\)$", source)
            if m:  # "Source: name (version)" when it differs from the binary version
                source, version = m.group(1), m.group(2)
            prev = out.get(source)
            binaries = (prev[1] if prev else []) + [binary]
            out[source] = (version if not prev else prev[0], binaries)

    with open(status_path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                flush()
                current = {}
                continue
            if line[0] in " \t" or ":" not in line:
                continue
            key, value = line.split(":", 1)
            current[key] = value.strip()
    flush()
    return out


def scan(installed, tracker, suite):
    missing, unfixed = [], []
    for source, (version, binaries) in sorted(installed.items()):
        for cve, info in tracker.get(source, {}).items():
            rel = info.get("releases", {}).get(suite)
            if not rel:
                continue
            status = rel.get("status")
            urgency = rel.get("urgency", "unknown")
            fixed = rel.get("fixed_version")
            entry = {"source": source, "installed": version, "cve": cve,
                     "urgency": urgency, "fixed": fixed, "binaries": binaries,
                     "description": (info.get("description") or "")[:160]}
            if status == "resolved" and fixed and fixed != "0":
                if compare_versions(version, fixed) < 0:
                    missing.append(entry)
            elif status == "open":
                unfixed.append(entry)
    return missing, unfixed


def write_report(path, suite, missing, unfixed, n_sources):
    def table(rows):
        lines = ["| CVE | Source package | Installed | Fixed in | Urgency |",
                 "| --- | --- | --- | --- | --- |"]
        for r in rows:
            lines.append(f"| {r['cve']} | {r['source']} | {r['installed']} | "
                         f"{r['fixed'] or '-'} | {r['urgency']} |")
        return "\n".join(lines)

    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"# VOID OS dependency vulnerability report ({suite})\n\n")
        fh.write(f"Source packages scanned: {n_sources}\n\n")
        fh.write(f"## Fix available but not in the image: {len(missing)}\n\n")
        fh.write((table(missing) if missing else "None.") + "\n\n")
        fh.write(f"## Open in Debian, no fix available yet: {len(unfixed)}\n\n")
        fh.write("These are tracked upstream; many are low urgency or do not affect "
                 "the VOID OS configuration. They are listed, not hidden.\n\n")
        fh.write((table(unfixed) if unfixed else "None.") + "\n")


def main(argv):
    if len(argv) != 5:
        print(__doc__, file=sys.stderr)
        return 2
    status_path, tracker_path, suite, report = argv[1:]
    installed = installed_sources(status_path)
    with open(tracker_path, encoding="utf-8") as fh:
        tracker = json.load(fh)
    missing, unfixed = scan(installed, tracker, suite)
    write_report(report, suite, missing, unfixed, len(installed))
    print(f"check-vulnerabilities: {len(installed)} source packages, "
          f"{len(missing)} with a fix not in the image, {len(unfixed)} open upstream -> {report}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
