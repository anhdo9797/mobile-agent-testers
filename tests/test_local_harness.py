import json
from pathlib import Path
import tempfile
import unittest

from harness.quota import evaluate, validate_config, Guardian, QuotaStop, atomic_json
from harness.knowledge import build_index, normalize, search, import_csv
from harness.android import assertion_result
from harness.cli import validate_plan, evaluate_case, report


def config():
    return {"enabled":True, "warning_usage_percent":80, "stop_usage_percent":90,
            "check_interval_seconds":1, "max_age_seconds":5,
            "required_windows":["five_hour","seven_day"],
            "auto_resume":{"enabled":False,"max_usage_percent":80,"check_interval_seconds":1}}


def snapshot(a, b, now=100):
    return {"observed_at":now,"rate_limits":{"five_hour":{"used_percentage":a},
                                            "seven_day":{"used_percentage":b}}}


class QuotaTests(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(evaluate(snapshot(79,0), config(), 100)[0], "OK")
        self.assertEqual(evaluate(snapshot(80,0), config(), 100)[0], "WARNING")
        self.assertEqual(evaluate(snapshot(90,0), config(), 100)[0], "WARNING")
        self.assertEqual(evaluate(snapshot(90.1,0), config(), 100)[0], "STOP")
        self.assertEqual(evaluate(snapshot(5,91), config(), 100)[0], "STOP")

    def test_unknown(self):
        self.assertEqual(evaluate(snapshot(1,1),config(),106)[0],"UNKNOWN")
        self.assertEqual(evaluate({},config(),100)[0],"UNKNOWN")
        self.assertEqual(evaluate(snapshot("50",1),config(),100)[0],"UNKNOWN")
        self.assertEqual(evaluate(snapshot(float("nan"),1),config(),100)[0],"UNKNOWN")

    def test_custom_threshold(self):
        c=config()
        c["stop_usage_percent"]=85
        self.assertEqual(evaluate(snapshot(86,0),c,100)[0],"STOP")
        c["stop_usage_percent"]=70
        with self.assertRaises(ValueError):
            validate_config(c)

    def test_missing_cache_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            g=Guardian(config(),p/"missing.json",p/"history.jsonl")
            with self.assertRaises(QuotaStop):
                g.check()
            self.assertIn("UNKNOWN",(p/"history.jsonl").read_text())


class KnowledgeTests(unittest.TestCase):
    def test_vietnamese(self):
        self.assertEqual(normalize("Đăng nhập"),"dang nhap")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            kb=p/"kb"
            kb.mkdir()
            (kb/"sample.jsonl").write_text(json.dumps({"id":"a","feature":"auth.login","title":"Đăng nhập hết hạn","kind":"bug"})+"\n",encoding="utf-8")
            self.assertEqual(build_index(kb,p/"db"),1)
            self.assertEqual(search(p/"db","dang nhap", "auth.login")[0]["id"],"a")

    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"a.csv").write_text("ID,Feature,Title\n1,auth,Login\n",encoding="utf-8")
            self.assertEqual(import_csv(p/"a.csv",p/"a.jsonl","demo",
                {"id":"ID","feature":"Feature","title":"Title"}),1)
            self.assertEqual(json.loads((p/"a.jsonl").read_text())["id"],"demo:1")


def case():
    return {"id":"TC-1","group":"edge","priority":"P0","title":"Check empty login",
            "expected":"Error appears","steps":["Tap login"],"preconditions":[],
            "source_refs":["a"],"assertions":[{"kind":"text_present","value":"Error"}],
            "rule_quote":"Error appears","uncertainty":""}


class PlanTests(unittest.TestCase):
    def test_matching(self):
        p={"applicability":[{"source_id":"a","decision":"PARTIAL_MATCH","reason":"New rule"}],
           "cases":[case()]}
        self.assertEqual(validate_plan(p,[{"id":"a"}],"Error appears",5),p)
        p["applicability"][0]["decision"]="NOT_MATCH"
        with self.assertRaises(ValueError):
            validate_plan(p,[{"id":"a"}],"Error appears",5)

    def test_uncertain_rule(self):
        p={"applicability":[{"source_id":"a","decision":"MATCH","reason":"Same feature"}],
           "cases":[case()]}
        validate_plan(p,[{"id":"a"}],"Unknown requirement",5)
        self.assertTrue(p["cases"][0]["uncertainty"])

    def test_assertion(self):
        self.assertTrue(assertion_result({"kind":"text_present","value":"Error"},{"nodes":[{"text":"Error"}]}))
        self.assertIsNone(assertion_result({"kind":"text_absent","value":"Error"},{"nodes":[]}))

    def test_no_evidence_no_pass(self):
        action={"preconditions_verified":True,"steps_completed":True}
        self.assertEqual(evaluate_case(case(),action,{},1)[0],"NEEDS_REVIEW")
        self.assertEqual(evaluate_case(case(),action,{},0)[0],"NEEDS_REVIEW")

    def test_report_on_stop(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            report(p,{"results":[]},{"cases":[case()]}, "QUOTA_PAUSED","STOP")
            self.assertIn("NOT_RUN",(p/"SUMMARY.md").read_text())
            self.assertEqual(json.loads((p/"checkpoint.json").read_text())["state"],"QUOTA_PAUSED")


if __name__ == "__main__":
    unittest.main()
