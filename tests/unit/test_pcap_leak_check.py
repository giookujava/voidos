"""Unit tests for tests/vm/pcap-leak-check.py using synthetic pcap files."""

import importlib.util
import os
import struct
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "pcap_leak_check", os.path.join(HERE, "..", "vm", "pcap-leak-check.py"))
plc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(plc)

HW = bytes.fromhex("525400123456")      # configured NIC MAC
RAND = bytes.fromhex("8a1b2c3d4e5f")    # randomised MAC
GW = bytes.fromhex("52550a000202")      # slirp gateway


def eth(src, ethertype, payload, dst=GW):
    return dst + src + struct.pack(">H", ethertype) + payload


def ipv4(proto, dst, l4):
    total = 20 + len(l4)
    hdr = struct.pack(">BBHHHBBH4s4s", 0x45, 0, total, 0, 0, 64, proto, 0,
                      bytes([10, 0, 2, 15]), bytes(dst))
    return hdr + l4


def udp(sport, dport):
    return struct.pack(">HHHH", sport, dport, 8, 0)


def tcp_syn(dport):
    return struct.pack(">HHIIBBHHH", 40000, dport, 0, 0, 0x50, 0x02, 65535, 0, 0)


def write_pcap(path, frames):
    with open(path, "wb") as fh:
        fh.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for f in frames:
            fh.write(struct.pack("<IIII", 0, 0, len(f), len(f)))
            fh.write(f)


class PcapLeakCheckTests(unittest.TestCase):
    def run_check(self, frames, offline=False):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "net.pcap")
            write_pcap(p, frames)
            results, _ = plc.check(p, "52:54:00:12:34:56", offline)
        return results

    def good_frames(self):
        return [eth(RAND, 0x0800, ipv4(17, [255, 255, 255, 255], udp(68, 67))),
                eth(RAND, 0x0800, ipv4(6, [198, 51, 100, 7], tcp_syn(9001))),
                eth(GW, 0x0800, ipv4(6, [10, 0, 2, 15], tcp_syn(40000)), dst=RAND)]

    def test_clean_capture_passes(self):
        results = self.run_check(self.good_frames())
        self.assertTrue(all(r.startswith("PASS") for r in results), results)

    def test_dns_leak_detected(self):
        results = self.run_check(self.good_frames() + [
            eth(RAND, 0x0800, ipv4(17, [10, 0, 2, 3], udp(51515, 53)))])
        self.assertTrue(any(r.startswith("FAILED") and ":53" in r for r in results), results)

    def test_ipv6_detected(self):
        results = self.run_check(self.good_frames() + [eth(RAND, 0x86DD, b"\x60" + b"\x00" * 39)])
        self.assertTrue(any(r.startswith("FAILED") and "IPv6" in r for r in results), results)

    def test_hardware_mac_detected(self):
        frames = [eth(HW, 0x0800, ipv4(17, [255, 255, 255, 255], udp(68, 67))),
                  eth(HW, 0x0800, ipv4(6, [198, 51, 100, 7], tcp_syn(443)))]
        results = self.run_check(frames)
        self.assertTrue(any(r.startswith("FAILED") and "hardware MAC" in r for r in results), results)

    def test_no_boot_evidence_fails(self):
        results = self.run_check([])
        self.assertTrue(any(r.startswith("FAILED") and "DHCP" in r for r in results), results)

    def test_firmware_ipv6_before_os_is_reported_not_failed(self):
        frames = [eth(HW, 0x86DD, b"\x60" + b"\x00" * 39)] + self.good_frames()
        results = self.run_check(frames)
        self.assertFalse(any(r.startswith("FAILED") for r in results), results)
        self.assertTrue(any(r.startswith("NOTE") and "firmware" in r for r in results), results)

    def test_ipv6_after_os_started_fails_even_with_hardware_mac(self):
        frames = self.good_frames() + [eth(HW, 0x86DD, b"\x60" + b"\x00" * 39)]
        results = self.run_check(frames)
        self.assertTrue(any(r.startswith("FAILED") and "IPv6" in r for r in results), results)

    def test_slirp_router_advertisement_is_host_side(self):
        slirp_v6 = bytes.fromhex("525500000002")
        frames = self.good_frames() + [eth(slirp_v6, 0x86DD, b"\x60" + b"\x00" * 39)]
        results = self.run_check(frames)
        self.assertFalse(any(r.startswith("FAILED") for r in results), results)

    def test_ipv6_failure_names_source_mac(self):
        frames = self.good_frames() + [eth(RAND, 0x86DD, b"\x60" + b"\x00" * 39)]
        results = self.run_check(frames)
        self.assertTrue(any("8a:1b:2c:3d:4e:5f" in r for r in results), results)

    def test_offline_mode(self):
        results = self.run_check([], offline=True)
        self.assertTrue(all(r.startswith("PASS") for r in results), results)


if __name__ == "__main__":
    unittest.main()
