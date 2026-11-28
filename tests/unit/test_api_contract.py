"""Contract test: void-status output <-> applications/api/status.schema.json <-> dashboard.

No third-party jsonschema library is used; the test checks the parts of the
schema that matter for the contract (required keys, allowed ids and states).
"""

import datetime as dt
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "applications", "includes.chroot", "usr", "lib", "void-status"))
sys.path.insert(0, os.path.join(ROOT, "applications", "includes.chroot", "usr", "lib", "void-dashboard"))

from test_void_status import Fixture  # noqa: E402
from void_status import checks  # noqa: E402
from void_status.cli import build_report  # noqa: E402
from void_dashboard import model as dashboard  # noqa: E402

with open(os.path.join(ROOT, "applications", "api", "status.schema.json"), encoding="utf-8") as fh:
    SCHEMA = json.load(fh)
STATES = set(SCHEMA["$defs"]["state"]["enum"])
CHECK_SCHEMA = SCHEMA["properties"]["checks"]["items"]
IDS = set(CHECK_SCHEMA["properties"]["id"]["enum"])


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        now = dt.datetime(2026, 11, 28, 12, 0, tzinfo=dt.timezone.utc)
        self.report = json.loads(json.dumps(build_report(checks.run_all(self.fx.env()), now)))

    def tearDown(self):
        self.fx.cleanup()

    def test_top_level_keys(self):
        self.assertEqual(set(self.report), set(SCHEMA["required"]))
        self.assertEqual(self.report["schema"], SCHEMA["properties"]["schema"]["const"])
        self.assertIn(self.report["overall"], STATES)

    def test_every_check_matches_schema(self):
        produced = set()
        for c in self.report["checks"]:
            self.assertEqual(set(c), set(CHECK_SCHEMA["required"]), c)
            self.assertIn(c["id"], IDS)
            self.assertIn(c["state"], STATES)
            produced.add(c["id"])
        self.assertEqual(produced, IDS, "schema id list and void-status checks diverged")

    def test_dashboard_only_uses_schema_ids_and_states(self):
        shown = {i for _, ids in dashboard.SECTIONS for i in ids}
        self.assertTrue(shown <= IDS, shown - IDS)
        self.assertEqual(set(dashboard.LABELS), STATES)


if __name__ == "__main__":
    unittest.main()
