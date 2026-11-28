#!/usr/bin/python3 -I
"""Generate a CycloneDX 1.5 SBOM for a VOID OS image.

Inputs are the dpkg status database of the built chroot, /etc/void-release
and (optionally) the Tor Browser metadata written by fetch-tor-browser.sh.

Usage: generate-sbom.py <dpkg-status> <void-release> <output.json> [tor-browser.meta]
"""

import datetime
import json
import sys
import uuid


def parse_kv(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.rstrip("\n").split("=", 1)
                    out[k.strip()] = v.strip().strip('"')
    except FileNotFoundError:
        pass
    return out


def parse_dpkg_status(path):
    packages, current = [], {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in list(fh) + ["\n"]:
            if line.strip() == "":
                if current.get("Status", "").endswith("installed") and \
                        "not-installed" not in current.get("Status", ""):
                    packages.append(current)
                current = {}
                continue
            if line[0] in " \t":
                continue  # continuation line (descriptions etc.)
            if ":" in line:
                key, value = line.split(":", 1)
                current[key] = value.strip()
    return packages


def main(argv):
    if len(argv) < 4:
        print(__doc__, file=sys.stderr)
        return 2
    status, release_path, output = argv[1], argv[2], argv[3]
    release = parse_kv(release_path)
    tb = parse_kv(argv[4]) if len(argv) > 4 else {}

    components = []
    for pkg in sorted(parse_dpkg_status(status), key=lambda p: p["Package"]):
        name, version, arch = pkg["Package"], pkg.get("Version", ""), pkg.get("Architecture", "")
        comp = {
            "type": "library" if name.startswith("lib") else "application",
            "name": name,
            "version": version,
            "purl": f"pkg:deb/debian/{name}@{version}?arch={arch}&distro=debian-{release.get('VOID_DEBIAN_SUITE', 'unknown')}",
        }
        if pkg.get("Source"):
            comp["properties"] = [{"name": "debian:source", "value": pkg["Source"]}]
        components.append(comp)

    if tb.get("TB_VERSION"):
        components.append({
            "type": "application",
            "name": "tor-browser",
            "version": tb["TB_VERSION"],
            "supplier": {"name": "The Tor Project"},
            "hashes": [{"alg": "SHA-256", "content": tb.get("TB_SHA256", "")}],
            "externalReferences": [{"type": "distribution", "url": tb.get("TB_URL", "")}],
            "properties": [{"name": "void:openpgp-signing-key", "value": tb.get("TB_SIGNING_KEY", "")}],
        })

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "component": {
                "type": "operating-system",
                "name": "VOID OS",
                "version": release.get("VOID_VERSION", "unknown"),
            },
            "tools": [{"name": "void-os/scripts/generate-sbom.py"}],
        },
        "components": components,
    }
    with open(output, "w", encoding="utf-8") as fh:
        json.dump(sbom, fh, indent=1)
    print(f"generate-sbom: {len(components)} components -> {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
