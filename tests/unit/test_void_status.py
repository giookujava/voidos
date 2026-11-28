"""Unit tests for void-status. Run: python3 -m unittest discover -s tests/unit -v

The checks run against a temporary fixture tree instead of the real /proc and
/sys, with fake `nft` output and a fake Tor control connection.
"""

import datetime as dt
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "applications", "includes.chroot",
                                "usr", "lib", "void-status"))

from void_status import checks  # noqa: E402
from void_status.cli import apply_staleness, build_report, detail_lines, summary_line  # noqa: E402
from void_status.model import State, overall_state  # noqa: E402
from void_status.tor_control import TorControlError, parse_bootstrap_phase  # noqa: E402

NOW = dt.datetime(2026, 11, 28, 12, 0, tzinfo=dt.timezone.utc)

GOOD_NFT = {"nftables": [
    {"metainfo": {"version": "1.1.3"}},
    {"table": {"family": "inet", "name": "void", "handle": 1}},
    {"chain": {"family": "inet", "table": "void", "name": "input", "type": "filter",
               "hook": "input", "prio": 0, "policy": "drop"}},
    {"chain": {"family": "inet", "table": "void", "name": "forward", "type": "filter",
               "hook": "forward", "prio": 0, "policy": "drop"}},
    {"chain": {"family": "inet", "table": "void", "name": "output", "type": "filter",
               "hook": "output", "prio": 0, "policy": "drop"}},
    {"rule": {"family": "inet", "table": "void", "chain": "output", "expr": [
        {"match": {"op": "==", "left": {"meta": {"key": "skuid"}}, "right": 101}},
        {"accept": None}]}},
]}

TOR_DONE = {
    "version": "0.4.8.16",
    "status/bootstrap-phase": 'NOTICE BOOTSTRAP PROGRESS=100 TAG=done SUMMARY="Done"',
    "status/circuit-established": "1",
    "net/listeners/dns": '"127.0.0.1:53"',
    "net/listeners/socks": '"127.0.0.1:9050" "127.0.0.1:9150"',
}

GOOD_SYSCTL = {
    "kernel/kptr_restrict": "2", "kernel/dmesg_restrict": "1",
    "kernel/randomize_va_space": "2", "kernel/unprivileged_bpf_disabled": "1",
    "kernel/yama/ptrace_scope": "2", "kernel/kexec_load_disabled": "1",
    "fs/protected_symlinks": "1", "fs/protected_hardlinks": "1", "fs/suid_dumpable": "0",
}

CMDLINE = ("BOOT_IMAGE=/live/vmlinuz boot=live components quiet init_on_alloc=1 "
           "init_on_free=1 slab_nomerge vsyscall=none randomize_kstack_offset=on pti=on "
           "systemd.swap=0 systemd.gpt_auto=0 ipv6.disable=1")


class Fixture:
    """A fake root filesystem plus fake command / Tor control backends."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.nft = (0, json.dumps(GOOD_NFT))
        self.tor = dict(TOR_DONE)
        self.tor_error = None
        self.tor_active = "active"
        self.write("/proc/cmdline", CMDLINE)
        self.write("/proc/mounts", "tmpfs /run/live/overlay tmpfs rw 0 0\n"
                                   "overlay / overlay rw 0 0\n")
        self.write("/proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n")
        self.write("/proc/cpuinfo", "processor\t: 0\nflags\t\t: fpu vme pae nx sse2\n")
        self.write("/etc/resolv.conf", "nameserver 127.0.0.1\n")
        self.write("/etc/void-release", 'VOID_VERSION="0.1.0"\nVOID_CHANNEL="experimental"\n'
                                        'VOID_BUILD_DATE="2026-11-20T00:00:00Z"\n'
                                        'VOID_DEBIAN_SUITE="trixie"\n')
        self.write("/sys/module/apparmor/parameters/enabled", "Y\n")
        self.write("/sys/kernel/security/apparmor/profiles",
                   "system_tor (enforce)\n/usr/bin/evince (enforce)\n")
        for key, value in GOOD_SYSCTL.items():
            self.write(f"/proc/sys/{key}", value + "\n")
        self.write("/etc/passwd", "root:x:0:0:root:/root:/bin/bash\n"
                                  "void:x:1000:1000:VOID:/home/void:/bin/bash\n")
        self.write("/etc/group", "root:x:0:\nnetdev:x:108:void\nvoid:x:1000:\n")
        self.write("/etc/shadow", "root:!*:20000:0:99999:7:::\nvoid:$y$j9T$abc:20000::::::\n")
        self.write("/run/void/session-token-issued", "")
        # IPv6 disabled in kernel: /proc/sys/net/ipv6 absent.

    def write(self, path, content):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content)

    def mkdir(self, path):
        os.makedirs(os.path.join(self.root, path.lstrip("/")), exist_ok=True)

    def env(self):
        def run(argv):
            if argv[:2] == ["nft", "-j"]:
                return self.nft
            if argv[:2] == ["systemctl", "is-active"]:
                return 0 if self.tor_active == "active" else 3, self.tor_active + "\n"
            return 127, ""

        def tor_getinfo(keys):
            if self.tor_error:
                raise TorControlError(self.tor_error)
            return {k: self.tor[k] for k in keys if k in self.tor}

        return checks.Env(root=self.root, run=run, tor_getinfo=tor_getinfo, now=lambda: NOW)

    def results(self):
        return {r.id: r for r in checks.run_all(self.env())}

    def cleanup(self):
        self.tmp.cleanup()


class VoidStatusTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def tearDown(self):
        self.fx.cleanup()

    # --- headline -----------------------------------------------------------------
    def test_all_good_is_protected(self):
        res = list(self.fx.results().values())
        self.assertEqual(overall_state(res), State.PROTECTED)

    def test_overall_never_protected_while_tor_bootstraps(self):
        self.fx.tor["status/bootstrap-phase"] = \
            'NOTICE BOOTSTRAP PROGRESS=45 TAG=requesting_descriptors SUMMARY="Asking"'
        self.fx.tor["status/circuit-established"] = "0"
        res = self.fx.results()
        self.assertEqual(res["tor"].state, State.WARNING)
        self.assertIn("45%", res["tor"].summary)
        self.assertNotEqual(overall_state(list(res.values())), State.PROTECTED)

    def test_broken_check_is_unverified_not_protected(self):
        def boom(env, ctx):
            raise RuntimeError("boom")
        boom.__name__ = "check_firewall"
        original = checks.CHECKS
        checks.CHECKS = (boom,) + original[1:]
        try:
            res = self.fx.results()
        finally:
            checks.CHECKS = original
        self.assertEqual(res["firewall"].state, State.UNVERIFIED)
        self.assertNotEqual(overall_state(list(res.values())), State.PROTECTED)

    # --- firewall -------------------------------------------------------------------
    def test_firewall_missing_is_failed(self):
        self.fx.nft = (0, json.dumps({"nftables": [{"metainfo": {}}]}))
        res = self.fx.results()
        self.assertEqual(res["firewall"].state, State.FAILED)
        self.assertEqual(overall_state(list(res.values())), State.FAILED)
        # Without the firewall, DNS protection cannot be claimed either.
        self.assertEqual(res["dns"].state, State.FAILED)

    def test_firewall_accept_policy_is_failed(self):
        data = json.loads(json.dumps(GOOD_NFT))
        data["nftables"][4]["chain"]["policy"] = "accept"
        self.fx.nft = (0, json.dumps(data))
        self.assertEqual(self.fx.results()["firewall"].state, State.FAILED)

    def test_firewall_unreadable_is_unverified(self):
        self.fx.nft = (1, "")
        self.assertEqual(self.fx.results()["firewall"].state, State.UNVERIFIED)

    # --- tor ------------------------------------------------------------------------
    def test_tor_not_running_is_failed(self):
        self.fx.tor_error = "no socket"
        self.fx.tor_active = "inactive"
        res = self.fx.results()
        self.assertEqual(res["tor"].state, State.FAILED)
        self.assertEqual(res["dns"].state, State.UNVERIFIED)

    def test_tor_running_but_unreadable_is_unverified(self):
        self.fx.tor_error = "permission denied"
        self.assertEqual(self.fx.results()["tor"].state, State.UNVERIFIED)

    # --- dns ------------------------------------------------------------------------
    def test_dns_external_resolver_is_failed(self):
        self.fx.write("/etc/resolv.conf", "nameserver 192.168.1.1\n")
        self.assertEqual(self.fx.results()["dns"].state, State.FAILED)

    def test_dns_without_tor_dnsport_is_failed(self):
        self.fx.tor["net/listeners/dns"] = ""
        self.assertEqual(self.fx.results()["dns"].state, State.FAILED)

    # --- ipv6 -----------------------------------------------------------------------
    def test_ipv6_enabled_with_firewall_is_warning(self):
        self.fx.write("/proc/sys/net/ipv6/conf/all/disable_ipv6", "0\n")
        self.fx.write("/proc/net/if_inet6", "fe800000000000000000000000000001 02 40 20 80 eth0\n")
        self.assertEqual(self.fx.results()["ipv6"].state, State.WARNING)

    def test_ipv6_enabled_without_firewall_is_failed(self):
        self.fx.write("/proc/sys/net/ipv6/conf/all/disable_ipv6", "0\n")
        self.fx.nft = (0, json.dumps({"nftables": []}))
        self.assertEqual(self.fx.results()["ipv6"].state, State.FAILED)

    # --- swap / persistence / encryption -----------------------------------------------
    def test_unencrypted_swap_is_failed(self):
        self.fx.write("/proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n"
                                     "/dev/sda2 partition 8388604 0 -2\n")
        res = self.fx.results()
        self.assertEqual(res["swap"].state, State.FAILED)
        self.assertEqual(res["encryption"].state, State.FAILED)

    def test_encrypted_swap_is_protected(self):
        self.fx.write("/proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n"
                                     "/dev/dm-1 partition 8388604 0 -2\n")
        self.fx.write("/sys/block/dm-1/dm/uuid", "CRYPT-PLAIN-swap\n")
        self.assertEqual(self.fx.results()["swap"].state, State.PROTECTED)

    def test_persistence_disabled_by_default(self):
        res = self.fx.results()
        self.assertEqual(res["persistence"].state, State.INFO)
        self.assertIn("Disabled", res["persistence"].summary)
        self.assertEqual(res["encryption"].state, State.PROTECTED)

    def test_encrypted_persistence_detected(self):
        self.fx.write("/proc/mounts", "overlay / overlay rw 0 0\n"
                      "/dev/mapper/sdb3 /run/live/persistence/sdb3 ext4 rw 0 0\n")
        self.fx.write("/sys/block/dm-0/dm/name", "sdb3\n")
        self.fx.write("/sys/block/dm-0/dm/uuid", "CRYPT-LUKS2-abcdef-sdb3\n")
        res = self.fx.results()
        self.assertEqual(res["persistence"].state, State.PROTECTED)
        self.assertIn("LUKS2", res["persistence"].summary)

    def test_unencrypted_persistence_is_failed(self):
        self.fx.write("/proc/mounts", "overlay / overlay rw 0 0\n"
                      "/dev/sdb3 /run/live/persistence/sdb3 ext4 rw 0 0\n")
        res = self.fx.results()
        self.assertEqual(res["persistence"].state, State.FAILED)
        self.assertEqual(res["encryption"].state, State.FAILED)

    # --- live / apparmor / kernel / integrity --------------------------------------------
    def test_live_session_detected(self):
        self.assertEqual(self.fx.results()["live"].state, State.PROTECTED)

    def test_not_live(self):
        self.fx.write("/proc/cmdline", "BOOT_IMAGE=/vmlinuz root=/dev/sda1")
        self.assertEqual(self.fx.results()["live"].state, State.NOT_AVAILABLE)

    def test_tor_browser_unconfined_is_warning(self):
        self.fx.mkdir("/opt/tor-browser/Browser")
        self.assertEqual(self.fx.results()["apparmor"].state, State.WARNING)

    def test_apparmor_disabled_is_failed(self):
        self.fx.write("/sys/module/apparmor/parameters/enabled", "N\n")
        self.assertEqual(self.fx.results()["apparmor"].state, State.FAILED)

    def test_kernel_hardening_mismatch_is_warning(self):
        self.fx.write("/proc/sys/kernel/kptr_restrict", "0\n")
        res = self.fx.results()["kernel"]
        self.assertEqual(res.state, State.WARNING)
        self.assertTrue(any("kptr_restrict" in d for d in res.details))

    def test_integrity_is_honestly_unverified(self):
        self.assertEqual(self.fx.results()["integrity"].state, State.UNVERIFIED)

    # --- mac / updates --------------------------------------------------------------------
    def test_permanent_mac_on_active_interface_is_warning(self):
        self.fx.mkdir("/sys/class/net/eth0/device")
        self.fx.write("/sys/class/net/eth0/operstate", "up\n")
        self.fx.write("/sys/class/net/eth0/carrier", "1\n")
        self.fx.write("/sys/class/net/eth0/addr_assign_type", "0\n")
        self.assertEqual(self.fx.results()["mac"].state, State.WARNING)
        self.fx.write("/sys/class/net/eth0/addr_assign_type", "3\n")
        self.assertEqual(self.fx.results()["mac"].state, State.PROTECTED)

    def test_old_build_warns(self):
        self.fx.write("/etc/void-release", 'VOID_BUILD_DATE="2026-08-01T00:00:00Z"\n')
        self.assertEqual(self.fx.results()["updates"].state, State.WARNING)

    # --- privileges / session password ---------------------------------------------------
    def test_privileges_good(self):
        self.assertEqual(self.fx.results()["privileges"].state, State.PROTECTED)

    def test_sudo_or_privileged_group_is_failed(self):
        self.fx.write("/usr/bin/sudo", "")
        self.assertEqual(self.fx.results()["privileges"].state, State.FAILED)

    def test_pkexec_only_counts_when_setuid(self):
        self.fx.write("/usr/bin/pkexec", "")
        path = os.path.join(self.fx.root, "usr/bin/pkexec")
        os.chmod(path, 0o755)
        self.assertEqual(self.fx.results()["privileges"].state, State.PROTECTED)
        os.chmod(path, 0o4755)
        self.assertEqual(self.fx.results()["privileges"].state, State.WARNING)

    def test_privileged_group_is_failed(self):
        self.fx.write("/etc/group", "root:x:0:\nnetdev:x:108:void\nsudo:x:27:void\n")
        self.assertEqual(self.fx.results()["privileges"].state, State.FAILED)

    def test_extra_uid0_and_root_password_are_failed(self):
        self.fx.write("/etc/passwd", "root:x:0:0::/root:/bin/sh\ntoor:x:0:0::/root:/bin/sh\n")
        self.assertEqual(self.fx.results()["privileges"].state, State.FAILED)
        self.fx.write("/etc/passwd", "root:x:0:0::/root:/bin/sh\n")
        self.fx.write("/etc/shadow", "root:$y$j9T$hash:20000::::::\n")
        self.assertEqual(self.fx.results()["privileges"].state, State.FAILED)

    def test_unexpected_group_is_warning(self):
        self.fx.write("/etc/group", "netdev:x:108:void\naudio:x:29:void\n")
        self.assertEqual(self.fx.results()["privileges"].state, State.WARNING)

    def test_summary_carries_privileges_reason_and_details(self):
        self.fx.write("/etc/group", "netdev:x:108:void\nusers:x:100:void\n")
        report = build_report(checks.run_all(self.fx.env()), NOW)
        line = summary_line(report)
        self.assertNotIn("\n", line)
        self.assertIn("privileges=warning", line)
        self.assertIn("privileges_why=", line)
        self.assertIn("users", line.split("privileges_why=")[1])
        self.assertTrue(any(d.startswith("void-status-detail: privileges=warning")
                            for d in detail_lines(report)))

    def test_session_password_states(self):
        self.assertEqual(self.fx.results()["session_password"].state, State.PROTECTED)
        self.fx.write("/run/void/session/token", "abc\n")
        self.assertEqual(self.fx.results()["session_password"].state, State.WARNING)
        os.remove(os.path.join(self.fx.root, "run/void/session-token-issued"))
        self.assertEqual(self.fx.results()["session_password"].state, State.FAILED)

    # --- report ---------------------------------------------------------------------------
    def test_stale_report_is_unverified(self):
        report = build_report(checks.run_all(self.fx.env()), NOW)
        self.assertEqual(report["overall"], "protected")
        stale = apply_staleness(report, NOW + dt.timedelta(minutes=10))
        self.assertEqual(stale["overall"], "unverified")
        fresh = apply_staleness(report, NOW + dt.timedelta(seconds=30))
        self.assertEqual(fresh["overall"], "protected")

    def test_parse_bootstrap_phase(self):
        parsed = parse_bootstrap_phase(
            'NOTICE BOOTSTRAP PROGRESS=100 TAG=done SUMMARY="Done here"')
        self.assertEqual(parsed["PROGRESS"], "100")
        self.assertEqual(parsed["SUMMARY"], "Done here")


if __name__ == "__main__":
    unittest.main()
