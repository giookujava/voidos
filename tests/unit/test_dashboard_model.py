"""Unit tests for the Privacy Dashboard view model (no GTK needed)."""

import datetime as dt
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "applications", "includes.chroot",
                                "usr", "lib", "void-dashboard"))

from void_dashboard import model  # noqa: E402

NOW = dt.datetime(2026, 11, 28, 12, 0, tzinfo=dt.timezone.utc)


def report(**overrides):
    base = {
        "schema": 1,
        "generated_at": NOW.isoformat(),
        "overall": "protected",
        "headline": "Protected: network traffic is routed through Tor.",
        "checks": [
            {"id": "tor", "title": "Tor connection", "state": "protected",
             "summary": "Connected to the Tor network.", "details": ["Tor 0.4.8"]},
            {"id": "firewall", "title": "Firewall", "state": "protected",
             "summary": "Fail-closed.", "details": []},
        ],
        "warnings": [],
    }
    base.update(overrides)
    return json.dumps(base)


def row(m, check_id):
    for _, rows in m.sections:
        for r in rows:
            if r.id == check_id:
                return r
    raise KeyError(check_id)


class DashboardModelTests(unittest.TestCase):
    def test_fresh_report_is_shown_as_is(self):
        m = model.build_model(report(), NOW)
        self.assertEqual(m.overall, "protected")
        self.assertEqual(row(m, "tor").state, "protected")

    def test_missing_report_is_unverified_everywhere(self):
        m = model.build_model(None, NOW)
        self.assertEqual(m.overall, "unverified")
        self.assertTrue(all(r.state == "unverified" for _, rows in m.sections for r in rows))

    def test_stale_report_is_unverified(self):
        m = model.build_model(report(), NOW + dt.timedelta(minutes=5))
        self.assertEqual(m.overall, "unverified")
        self.assertIn("stale", m.warnings[0])

    def test_malformed_and_wrong_schema(self):
        self.assertEqual(model.build_model("{not json", NOW).overall, "unverified")
        self.assertEqual(model.build_model(report(schema=99), NOW).overall, "unverified")
        self.assertEqual(model.build_model(report(generated_at="yesterday"), NOW).overall, "unverified")

    def test_check_missing_from_report_is_unverified_not_protected(self):
        m = model.build_model(report(), NOW)
        self.assertEqual(row(m, "dns").state, "unverified")
        self.assertEqual(row(m, "integrity").state, "unverified")

    def test_unknown_state_is_unverified(self):
        m = model.build_model(report(overall="super-safe", checks=[
            {"id": "tor", "title": "Tor", "state": "totally-fine", "summary": ""}]), NOW)
        self.assertEqual(m.overall, "unverified")
        self.assertEqual(row(m, "tor").state, "unverified")

    def test_all_dashboard_items_are_present(self):
        ids = {r.id for _, rows in model.build_model(report(), NOW).sections for r in rows}
        for required in ("network", "tor", "firewall", "dns", "encryption", "apparmor",
                         "privileges", "session_password",
                         "integrity", "live", "persistence", "updates"):
            self.assertIn(required, ids)


if __name__ == "__main__":
    unittest.main()
