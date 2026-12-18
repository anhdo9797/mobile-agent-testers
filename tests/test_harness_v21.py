"""Offline acceptance tests for V2.1 guard, retrieval and evidence contracts."""
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zlib

from harness.evidence import valid_png, validate_contracts
from harness.knowledge import build_index, canonical_feature, import_csv, sanitize, search
from harness.quota import Guardian, QuotaStop, atomic_json, capture_statusline, evaluate
from harness.android import Android, DeviceError

PACKAGE = "com.example.qa"


def png():
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


def observation(root, name, text, package=PACKAGE):
    shot, tree = root / (name + ".png"), root / (name + ".xml")
    shot.write_bytes(png())
    tree.write_text('<hierarchy><node package="%s" text="%s" resource-id="id"/></hierarchy>' % (package, text))
    return {"screenshot": str(shot), "hierarchy": str(tree),
            "sha256": hashlib.sha256(shot.read_bytes()).hexdigest(),
            "hierarchy_sha256": hashlib.sha256(tree.read_bytes()).hexdigest()}


def assert_text(value):
    return {"kind": "text_present", "value": value}


def case():
    return {"id": "TC1", "review_status": "SUPPORTED", "rule_quote": "Error appears after submit",
            "steps": ["Tap Submit"], "precondition_assertions": [assert_text("Submit")],
            "step_contracts": [{"action": "tap", "target": "Submit", "assertions": [assert_text("Error")]}],
            "assertions": [assert_text("Error")]}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.before = observation(self.root, "before", "Submit")
        self.after = observation(self.root, "after", "Error")
        self.events = [{"action": {"action": "tap", "target": "Submit"}, "before": self.before, "after": self.after}]
        self.case = case()

    def tearDown(self):
        self.tmp.cleanup()

    def result(self):
        return validate_contracts(self.case, self.events, self.before, self.after, PACKAGE, self.root)[0]

    def test_valid_png(self):
        self.assertTrue(valid_png(png()))
        self.assertFalse(valid_png(b"\x89PNG\r\n\x1a\n" + b"bad" * 100))
        self.assertFalse(valid_png(png()[:-4]))

    def test_supported_contract(self):
        self.assertEqual(self.result(), "PASS")

    def test_wrong_step(self):
        self.events[0]["action"]["target"] = "Other"
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_missing_step(self):
        self.events.clear()
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_uncertain_case(self):
        self.case["uncertainty"] = "Unconfirmed rule"
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_bad_precondition(self):
        self.case["precondition_assertions"] = [assert_text("Wrong")]
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_bad_assertion(self):
        self.case["assertions"] = [assert_text("Other")]
        self.assertEqual(self.result(), "FAIL")

    def test_corrupted_xml_even_with_correct_hash(self):
        p = Path(self.after["hierarchy"])
        p.write_text("not XML")
        self.after["hierarchy_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_foreign_package(self):
        other = observation(self.root, "foreign", "Error", "com.other.app")
        self.after = other
        self.events[0]["after"] = other
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_changed_evidence_hash(self):
        self.after["sha256"] = "bad"
        self.assertEqual(self.result(), "NEEDS_REVIEW")

    def test_unreviewed_plan(self):
        self.case.pop("review_status")
        self.assertEqual(self.result(), "NEEDS_REVIEW")


class KnowledgeTests(unittest.TestCase):
    def test_seed_and_synonyms(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            self.assertEqual(build_index(p, p / "index.db", include_seed=True), 30)
            self.assertEqual(canonical_feature("Đăng nhập"), "auth.login")
            self.assertIn("BP-OTP-TIME", [r["id"] for r in search(p / "index.db", "mã xác minh hết hạn", "auth.login.otp")])
            self.assertIn("BP-AD-REWARD", [r["id"] for r in search(p / "index.db", "quảng cáo nhận thưởng", "monetization.ads.rewarded")])

    def test_sanitized_import(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "bugs.csv").write_text("ID,Feature,Title\n1,login,Login for real@example.org failed\n")
            import_csv(p / "bugs.csv", p / "bugs.jsonl", "demo", {"id":"ID", "feature":"Feature", "title":"Title"}, "bug")
            r = json.loads((p / "bugs.jsonl").read_text())
            self.assertEqual(r["kind"], "bug")
            self.assertEqual(r["feature"], "auth.login")
            self.assertNotIn("real@example.org", r["title"])
            self.assertNotIn("mySecret", sanitize("token: mySecret"))


def quota_config():
    return {"enabled": True, "warning_usage_percent": 80, "stop_usage_percent": 90,
            "check_interval_seconds": 0.05, "max_age_seconds": 10,
            "required_windows": ["five_hour", "seven_day"],
            "auto_resume": {"enabled": False, "max_usage_percent": 80, "check_interval_seconds": 1}}


def snapshot(a, b, timestamp=None):
    return {"observed_at": time.time() if timestamp is None else timestamp,
            "rate_limits": {"five_hour": {"used_percentage": a}, "seven_day": {"used_percentage": b}}}


class QuotaTests(unittest.TestCase):
    def test_stop_boundary_and_missing(self):
        c = quota_config()
        self.assertEqual(evaluate(snapshot(90, 40), c)[0], "WARNING")
        self.assertEqual(evaluate(snapshot(90.01, 40), c)[0], "STOP")
        self.assertEqual(evaluate(snapshot(10, 91), c)[0], "STOP")
        self.assertEqual(evaluate({}, c)[0], "UNKNOWN")

    def test_same_redraw_not_fresh(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "quota.json"
            sample = json.dumps(snapshot(80, 20))
            with patch("harness.quota.sys.stdin", io.StringIO(sample)), patch("harness.quota.time.time", return_value=100):
                capture_statusline(path)
            with patch("harness.quota.sys.stdin", io.StringIO(sample)), patch("harness.quota.time.time", return_value=130):
                capture_statusline(path)
            self.assertEqual(json.loads(path.read_text())["observed_at"], 100)
            self.assertEqual(evaluate(json.loads(path.read_text()), quota_config(), now=130)[0], "UNKNOWN")

    def test_guard_stops_child_process(self):
        import threading
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            cache = p / "quota.json"
            atomic_json(cache, snapshot(10, 20))
            g = Guardian(quota_config(), cache, p / "history.jsonl")
            def cross_limit():
                time.sleep(0.15)
                atomic_json(cache, snapshot(91, 20))
            t = threading.Thread(target=cross_limit)
            t.start()
            started = time.monotonic()
            try:
                with self.assertRaises(QuotaStop):
                    g.run([sys.executable, "-c", "import time; time.sleep(20)"], "", str(p), timeout=5)
                self.assertLess(time.monotonic() - started, 4)
            finally:
                t.join()


class GatewayTests(unittest.TestCase):
    def test_rejects_shell_injection_in_serial_and_package(self):
        with self.assertRaises(ValueError):
            Android("emu;id", PACKAGE)
        with self.assertRaises(ValueError):
            Android("emulator-5554", "bad.package;id")

    def test_requires_target_foreground(self):
        device = Android.__new__(Android)
        with patch.object(Android, "foreground", return_value=False):
            with self.assertRaises(DeviceError):
                device.act({"action": "tap", "target": "Submit"}, {})


if __name__ == "__main__":
    unittest.main()
