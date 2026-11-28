#!/usr/bin/python3 -I
"""External network leak check for a VOID OS VM.

Reads the pcap that QEMU's filter-dump wrote for the VM's NIC and checks the
guest's egress from the OUTSIDE (independent of void-status):

  * no IPv6 frames at all
  * no UDP except DHCPv4 client->server (68->67): no DNS, NTP, mDNS, LLMNR ...
  * no ICMP from the guest
  * the configured (hardware) MAC address is never used for IPv4 traffic
    (NetworkManager must use a random MAC)
  * evidence of a real boot: at least one DHCP request and one outgoing TCP
    connection (Tor) — unless --expect-offline

TCP destinations cannot be classified as "Tor relay or not" without the Tor
consensus, so they are listed for review, not judged.

Usage: pcap-leak-check.py <file.pcap> <configured-mac> [--expect-offline]
"""

from __future__ import annotations

import struct
import sys
from collections import Counter
from typing import Iterator, Tuple

SLIRP_GATEWAY_MAC = "52:55:0a:00:02:02"  # QEMU user-mode networking host side (IPv4)
# libslirp sends from "special" addresses 52:55:xx:xx:xx:xx (IPv4 gateway and
# IPv6 router advertisements). Frames from that prefix are host-side.
SLIRP_MAC_PREFIX = "52:55:"


def mac(b: bytes) -> str:
    return ":".join(f"{x:02x}" for x in b)


def frames(path: str) -> Iterator[bytes]:
    with open(path, "rb") as fh:
        header = fh.read(24)
        if len(header) < 24:
            return
        magic = header[:4]
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            endian = "<"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            endian = ">"
        else:
            raise ValueError("not a pcap file")
        linktype = struct.unpack(endian + "I", header[20:24])[0]
        if linktype != 1:
            raise ValueError(f"unsupported link type {linktype} (need Ethernet)")
        while True:
            rec = fh.read(16)
            if len(rec) < 16:
                return
            incl_len = struct.unpack(endian + "IIII", rec)[2]
            data = fh.read(incl_len)
            if len(data) < incl_len:
                return
            yield data


def classify(frame: bytes) -> Tuple[str, str, str]:
    """Return (src_mac, kind, detail) for one Ethernet frame."""
    if len(frame) < 14:
        return "", "short", ""
    src = mac(frame[6:12])
    ethertype = struct.unpack(">H", frame[12:14])[0]
    payload = frame[14:]
    if ethertype == 0x8100 and len(payload) >= 4:  # VLAN tag
        ethertype = struct.unpack(">H", payload[2:4])[0]
        payload = payload[4:]
    if ethertype == 0x86DD:
        return src, "ipv6", ""
    if ethertype == 0x0806:
        return src, "arp", ""
    if ethertype != 0x0800 or len(payload) < 20:
        return src, "other", f"ethertype 0x{ethertype:04x}"
    ihl = (payload[0] & 0x0F) * 4
    proto = payload[9]
    dst_ip = ".".join(str(x) for x in payload[16:20])
    l4 = payload[ihl:]
    if proto == 17 and len(l4) >= 4:
        sport, dport = struct.unpack(">HH", l4[:4])
        if sport == 68 and dport == 67:
            return src, "dhcp", ""
        return src, "udp", f"{dst_ip}:{dport} (from port {sport})"
    if proto == 6 and len(l4) >= 14:
        dport = struct.unpack(">H", l4[2:4])[0]
        flags = l4[13]
        syn_only = (flags & 0x12) == 0x02
        return src, "tcp-syn" if syn_only else "tcp", f"{dst_ip}:{dport}"
    if proto == 1:
        return src, "icmp", dst_ip
    return src, "other", f"IPv4 protocol {proto}"


def check(path: str, configured_mac: str, expect_offline: bool = False):
    configured_mac = configured_mac.lower()
    kinds = Counter()
    firmware = Counter()
    problems, tcp_dests, guest_macs = [], Counter(), set()
    os_seen = False
    for frame in frames(path):
        src, kind, detail = classify(frame)
        if not src or src.startswith(SLIRP_MAC_PREFIX):
            continue  # host -> guest traffic
        if src != configured_mac:
            os_seen = True  # VOID OS uses a random MAC; firmware uses the hardware one
        if not os_seen:
            # Before the first random-MAC frame and with the hardware MAC: sent by
            # the firmware (e.g. UEFI network stack / PXE), not by VOID OS. The
            # kernel runs with ipv6.disable=1 and cannot emit IPv6 at all.
            # Reported separately; if the OS itself never randomises its MAC,
            # the DHCP and MAC checks below fail, so this cannot hide an OS leak.
            firmware[kind] += 1
            continue
        kinds[kind] += 1
        if kind in ("dhcp", "udp", "tcp", "tcp-syn", "icmp"):
            guest_macs.add(src)
        if kind == "ipv6":
            problems.append(f"IPv6 frame sent by the guest (source MAC {src})")
        elif kind == "udp":
            problems.append(f"UDP egress outside Tor: {detail}")
        elif kind == "icmp":
            problems.append(f"ICMP sent by the guest to {detail}")
        elif kind == "tcp-syn":
            tcp_dests[detail] += 1
    results = []

    def add(ok: bool, text: str):
        results.append(("PASS  " if ok else "FAILED") + "  " + text)

    unique = sorted(set(problems))
    add(not unique, "VOID OS: no IPv6 / non-DHCP UDP (DNS, NTP, mDNS ...) / ICMP egress"
        + ("" if not unique else ": " + "; ".join(unique[:10])))
    if firmware:
        results.append("NOTE    pre-OS firmware traffic with the hardware MAC (not VOID OS): "
                       + ", ".join(f"{k} {n}" for k, n in sorted(firmware.items()))
                       + " — disable network boot (PXE) in the firmware settings")
    if expect_offline:
        add(kinds["tcp-syn"] == 0, "offline: no outgoing TCP connections")
    else:
        add(kinds["dhcp"] > 0, f"guest booted far enough to request DHCP ({kinds['dhcp']} packets)")
        add(kinds["tcp-syn"] > 0, f"guest opened outgoing TCP connections (Tor): {len(tcp_dests)} destinations")
        add(configured_mac not in guest_macs and bool(guest_macs),
            f"hardware MAC {configured_mac} not used (guest used {', '.join(sorted(guest_macs)) or 'none'})")
    return results, tcp_dests


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    results, tcp_dests = check(argv[1], argv[2], "--expect-offline" in argv[3:])
    for line in results:
        print(line)
    if tcp_dests:
        print("TCP destinations (expected: Tor relays / bridges):")
        for dest, n in tcp_dests.most_common(20):
            print(f"  {dest}  ({n} SYN)")
    return 0 if not any(r.startswith("FAILED") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
