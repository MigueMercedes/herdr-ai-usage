"""codex_usage.py: parse Codex rate_limits snapshots (synthetic)."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("codex_usage", Path(__file__).with_name("codex_usage.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class CodexTests(unittest.TestCase):
    def test_maps_primary_and_secondary(self):
        rl = {"plan_type": "plus",
              "primary": {"used_percent": 12.0, "window_minutes": 300, "resets_at": 1800000000},
              "secondary": {"used_percent": 81.0, "window_minutes": 10080, "resets_at": 1800500000}}
        out = c.parse(("2026-11-01T06:47:02.368Z", rl))
        self.assertEqual(out["plan"], "plus")
        self.assertEqual([(w["label"], w["used_percent"]) for w in out["windows"]],
                         [("Current session", 12.0), ("Current week", 81.0)])
        self.assertTrue(out["windows"][0]["resets_at"].endswith("+00:00"))

    def test_no_data_is_unavailable_not_free(self):
        out = c.parse(None)
        self.assertFalse(out["windows"])
        self.assertTrue(out["unavailable_reason"])

    def test_newer_windowless_limit_does_not_hide_codex_windows(self):
        import json, os, tempfile
        d = tempfile.mkdtemp()
        good = {"limit_id": "codex", "plan_type": "plus",
                "primary": {"used_percent": 58.0, "window_minutes": 300, "resets_at": 1800000000}, "secondary": None}
        empty = {"limit_id": "premium", "plan_type": "plus", "primary": None, "secondary": None}
        with open(os.path.join(d, "a.jsonl"), "w") as f:
            for ts, rl in (("2026-11-04T18:00:00Z", good), ("2026-11-04T18:18:54Z", empty)):
                f.write(json.dumps({"timestamp": ts, "payload": {"rate_limits": rl}}) + "\n")
        old, c.SESSIONS = c.SESSIONS, d
        try:
            ts, rl = c.latest_snapshot()
        finally:
            c.SESSIONS = old
        self.assertEqual(rl["limit_id"], "codex")


if __name__ == "__main__":
    unittest.main()
