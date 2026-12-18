"""Development-mode quota bypass and opt-in regression tests, offline only."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from harness.quota import Guardian, QuotaStop, atomic_json, evaluate, validate_config


def enabled_config():
    return {"enabled": True, "warning_usage_percent": 80, "stop_usage_percent": 90,
            "check_interval_seconds": 0.05, "max_age_seconds": 10,
            "required_windows": ["five_hour", "seven_day"],
            "auto_resume": {"enabled": False, "max_usage_percent": 80,
                            "check_interval_seconds": 1}}


def snapshot(usage, age=0):
    return {"observed_at": time.time() - age,
            "rate_limits": {"five_hour": {"used_percentage": usage},
                            "seven_day": {"used_percentage": 35}}}


class OptionalQuotaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cache = self.root / "quota.json"
        self.history = self.root / "history.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def guardian(self, config):
        return Guardian(config, self.cache, self.history)

    def test_missing_cache_disabled(self):
        g = self.guardian({"enabled": False})
        self.assertEqual(g.check(), ("DISABLED", {}))
        self.assertFalse(self.cache.exists())
        self.assertEqual(g.check(), ("DISABLED", {}))
        self.assertEqual(len(self.history.read_text().splitlines()), 1)
        self.assertEqual(json.loads(self.history.read_text())["state"], "DISABLED")

    def test_legacy_config_defaults_disabled(self):
        c = enabled_config()
        c.pop("enabled")
        self.assertEqual(self.guardian(c).check(), ("DISABLED", {}))
        self.assertEqual(evaluate({}, c), ("DISABLED", {}))

    def test_disabled_never_reads_provider_or_cache(self):
        g = self.guardian({"enabled": False, "provider_command": ["unused"]})
        with patch("harness.quota.subprocess.run") as provider, patch.object(Path, "read_text") as cache:
            self.assertEqual(g.check(), ("DISABLED", {}))
            provider.assert_not_called()
            cache.assert_not_called()

    def test_disabled_ignores_stale_or_high_snapshot(self):
        g = self.guardian({"enabled": False})
        for data in (snapshot(35, age=500), snapshot(99), {"bad": True}):
            atomic_json(self.cache, data)
            self.assertEqual(g.check(), ("DISABLED", {}))
        self.assertFalse(g.wait_for_resume())

    def test_disabled_runs_process_without_telemetry(self):
        g = self.guardian({"enabled": False})
        result = g.run([sys.executable, "-c", "import sys; print(sys.stdin.read())"],
                       "planner input", str(self.root), timeout=5)
        self.assertEqual(result.strip(), "planner input")

    def test_disabled_preserves_process_timeout(self):
        g = self.guardian({"enabled": False})
        started = time.monotonic()
        with self.assertRaises(TimeoutError):
            g.run([sys.executable, "-c", "import time; time.sleep(20)"],
                  "", str(self.root), timeout=0.2)
        self.assertLess(time.monotonic() - started, 5)

    def test_disabled_preserves_nonzero_exit(self):
        g = self.guardian({"enabled": False})
        with self.assertRaisesRegex(RuntimeError, "code 7"):
            g.run([sys.executable, "-c", "raise SystemExit(7)"], "", str(self.root), timeout=5)

    def test_opt_in_preserves_threshold(self):
        g = self.guardian(enabled_config())
        atomic_json(self.cache, snapshot(90))
        self.assertEqual(g.check()[0], "WARNING")
        atomic_json(self.cache, snapshot(90.01))
        with self.assertRaises(QuotaStop):
            g.check()

    def test_opt_in_preserves_missing_and_stale_stop(self):
        g = self.guardian(enabled_config())
        with self.assertRaises(QuotaStop):
            g.check()
        atomic_json(self.cache, snapshot(20, age=500))
        with self.assertRaises(QuotaStop):
            g.check()

    def test_invalid_enabled_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_config({"enabled": "false"})


if __name__ == "__main__":
    unittest.main()
