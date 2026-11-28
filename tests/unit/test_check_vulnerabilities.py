"""Unit tests for scripts/check-vulnerabilities.py."""

import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "check_vulnerabilities", os.path.join(HERE, "..", "..", "scripts", "check-vulnerabilities.py"))
cv = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cv)

STATUS = """Package: libssl3t64
Status: install ok installed
Source: openssl
Version: 3.5.1-1
Architecture: amd64

Package: tor
Status: install ok installed
Version: 0.4.8.16-1
Architecture: amd64

Package: removed-pkg
Status: deinstall ok config-files
Version: 1.0-1

Package: libfoo1
Status: install ok installed
Source: foo (2.0-3)
Version: 2.0-3+b1
"""

TRACKER = {
    "openssl": {
        "CVE-2099-0001": {"releases": {"trixie": {"status": "resolved", "fixed_version": "3.5.1-2", "urgency": "high"}}},
        "CVE-2099-0002": {"releases": {"trixie": {"status": "resolved", "fixed_version": "3.0.0-1", "urgency": "low"}}},
    },
    "tor": {
        "CVE-2099-0003": {"releases": {"trixie": {"status": "open", "urgency": "unimportant"}}},
        "CVE-2099-0004": {"releases": {"bookworm": {"status": "open"}}},
    },
    "foo": {
        "CVE-2099-0005": {"releases": {"trixie": {"status": "resolved", "fixed_version": "0", "urgency": "low"}}},
    },
    "removed-pkg": {
        "CVE-2099-0006": {"releases": {"trixie": {"status": "open"}}},
    },
}


class VersionCompareTests(unittest.TestCase):
    def check(self, a, b, expected):
        result = cv.compare_versions(a, b)
        self.assertEqual((result > 0) - (result < 0), expected, f"{a} vs {b}")

    def test_debian_policy_examples(self):
        self.check("1.0", "1.0", 0)
        self.check("1.0-1", "1.0-2", -1)
        self.check("1.0~rc1", "1.0", -1)        # tilde sorts before everything
        self.check("1.0", "1.0+deb13u1", -1)
        self.check("1:0.9", "2.0", 1)          # epoch wins
        self.check("2.10", "2.9", 1)           # numeric, not lexical
        self.check("3.5.1-1", "3.5.1-2", -1)
        self.check("0.4.8.16-1", "0.4.8.9-1", 1)
        self.check("1.0a", "1.0", 1)
        self.check("1.0-1~bpo1", "1.0-1", -1)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.status = os.path.join(self.tmp.name, "status")
        with open(self.status, "w", encoding="utf-8") as fh:
            fh.write(STATUS)

    def tearDown(self):
        self.tmp.cleanup()

    def test_installed_sources(self):
        inst = cv.installed_sources(self.status)
        self.assertEqual(inst["openssl"][0], "3.5.1-1")
        self.assertEqual(inst["foo"][0], "2.0-3")      # source version, not binNMU
        self.assertNotIn("removed-pkg", inst)

    def test_scan_classification(self):
        missing, unfixed = cv.scan(cv.installed_sources(self.status), TRACKER, "trixie")
        self.assertEqual([m["cve"] for m in missing], ["CVE-2099-0001"])
        self.assertEqual([u["cve"] for u in unfixed], ["CVE-2099-0003"])

    def test_report_and_exit_status(self):
        tracker_path = os.path.join(self.tmp.name, "tracker.json")
        report = os.path.join(self.tmp.name, "report.md")
        import json
        with open(tracker_path, "w", encoding="utf-8") as fh:
            json.dump(TRACKER, fh)
        rc = cv.main(["x", self.status, tracker_path, "trixie", report])
        self.assertEqual(rc, 1)
        with open(report, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("CVE-2099-0001", text)
        self.assertIn("CVE-2099-0003", text)


if __name__ == "__main__":
    unittest.main()
