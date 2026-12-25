"""claude-swap source: mapping and privacy (synthetic fixtures)."""
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("usage", Path(__file__).with_name("usage.py"))
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)

FIXTURE = {"schemaVersion": 1, "activeAccountNumber": 2, "accounts": [
    {"number": 1, "alias": "alpha", "email": "someone@example.com", "organizationUuid": "uuid-1",
     "active": False, "usageStatus": "ok",
     "usage": {"fiveHour": {"pct": 4, "resetsAt": "2026-11-01T06:00:00+00:00"},
               "sevenDay": {"pct": 33, "resetsAt": "2026-11-05T02:00:00+00:00"},
               "scoped": [{"name": "Fable", "pct": 1, "resetsAt": "2026-11-05T02:00:00+00:00"}]}},
    {"number": 2, "alias": None, "email": "beta@example.com", "active": True, "usageStatus": "ok",
     "usage": {"fiveHour": {"pct": 2}, "sevenDay": {"pct": 1}, "scoped": []}},
]}


class CswapTests(unittest.TestCase):
    def run_fixture(self, data, code=0):
        out = json.dumps(data) if not isinstance(data, str) else data
        with patch.object(u.subprocess, "run", return_value=subprocess.CompletedProcess([], code, out)):
            return u.fetch_cswap()

    def test_maps_accounts_and_windows(self):
        rows = self.run_fixture(FIXTURE)
        self.assertEqual([r["account"] for r in rows], ["alpha", "cuenta 2"])
        self.assertEqual([w["label"] for w in rows[0]["windows"]],
                         ["Current session", "Current week", "Fable week"])
        self.assertEqual(rows[0]["windows"][1]["used_percent"], 33)
        self.assertTrue(rows[1]["active"])

    def test_marks_stale_readings(self):
        import copy
        data = copy.deepcopy(FIXTURE)
        data["accounts"][0]["usageAgeSeconds"] = 2830
        data["accounts"][1]["usageAgeSeconds"] = 30
        rows = self.run_fixture(data)
        self.assertTrue(rows[0].get("stale"))
        self.assertIn("puede estar agotada", rows[0]["details"][0])
        self.assertFalse(rows[1].get("stale"))

    def test_never_leaks_email_or_org(self):
        blob = json.dumps(self.run_fixture(FIXTURE))
        for secretish in ("example.com", "uuid-1"):
            self.assertNotIn(secretish, blob)

    def test_bad_output_is_an_error_not_free_quota(self):
        rows = self.run_fixture("not json")
        self.assertTrue(rows[0]["error"])
        self.assertFalse(rows[0].get("windows"))


if __name__ == "__main__":
    unittest.main()
