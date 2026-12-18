"""Skill structure, routing and evidence-linkage tests; no model or device."""
import json
from pathlib import Path
import tempfile
import unittest

from harness.skill_loader import (ROOT, REFERENCES, fingerprint, load_skills,
                                  record_activation, skill_names, validate_action_decision,
                                  collect_suspicions)


class SkillTests(unittest.TestCase):
    def test_all_entrypoints_and_linked_resources(self):
        import re
        for name in REFERENCES:
            directory = ROOT / name
            entry = (directory / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("\nname: " + name + "\n", entry)
            self.assertIn("\ndescription:", entry)
            self.assertTrue((directory / "agents/openai.yaml").is_file())
            for link in re.findall(r"\]\(((?:references|assets)/[^)]+)\)", entry):
                self.assertTrue((directory / link).is_file(), name + ":" + link)
            phase = "execution" if name in ("execution", "bug-reproduction") else "plan"
            text, refs = load_skills((name,), phase)
            self.assertTrue(text.strip())
            self.assertTrue(all(len(r["sha256"]) == 64 for r in refs))

    def test_plan_routing(self):
        names = skill_names("plan")
        self.assertNotIn("monetization-testing", names)
        text, refs = load_skills(names, "plan")
        paths = [r["path"] for r in refs]
        self.assertIn("android-testing/references/risk-matrix.md", paths)
        self.assertNotIn("android-testing/references/action-playbook.md", paths)
        self.assertIn("PARTIAL_MATCH", text)
        self.assertIn("test-design/references/contracts.md", paths)
        self.assertIn("monetization-testing", skill_names("plan", monetization=True))

    def test_execution_routing_and_budget(self):
        text, refs = load_skills(skill_names("execution"), "execution")
        paths = [r["path"] for r in refs]
        self.assertIn("android-testing/references/action-playbook.md", paths)
        self.assertNotIn("test-design/SKILL.md", paths)
        self.assertNotIn("android-testing/references/risk-matrix.md", paths)
        self.assertIn("evidence-validation/references/oracles.md", paths)
        self.assertLess(len(text.encode()), 30000)
        self.assertIn("bug-reproduction", skill_names("execution", regression=True))

    def test_review_uses_gate_and_oracle(self):
        text, refs = load_skills(skill_names("review"), "review")
        self.assertIn("NEEDS_REVIEW", text)
        self.assertEqual({p["path"].split("/")[0] for p in refs},
                         {"test-plan-review", "evidence-validation"})

    def test_unknown_duplicate_traversal(self):
        for names in (("../evil",), ("unknown",), ("execution", "execution")):
            with self.assertRaises(ValueError):
                load_skills(names, "execution")

    def test_activation_log_and_fingerprint(self):
        names = skill_names("review")
        self.assertEqual(fingerprint(names, "review"), fingerprint(names, "review"))
        self.assertNotEqual(fingerprint(names, "review"),
                            fingerprint(skill_names("plan"), "plan"))
        _, records = load_skills(names, "review")
        with tempfile.TemporaryDirectory() as d:
            record_activation(d, "review", records)
            row = json.loads((Path(d) / "skill-usage.jsonl").read_text())
            self.assertEqual(row["resources"], records)
            self.assertEqual(row["phase"], "review")

    def test_missing_and_stale_observation(self):
        value = {"action":"tap", "target":"Submit", "text":"",
                 "observation_id":"OBS-002", "observed":"Submit shown",
                 "reason":"Next supported step", "uncertainty":""}
        self.assertEqual(validate_action_decision(value, "OBS-002"), value)
        with self.assertRaises(ValueError):
            validate_action_decision(value, "OBS-003")
        bad = dict(value)
        bad.pop("observed")
        with self.assertRaises(ValueError):
            validate_action_decision(bad, "OBS-002")
        with self.assertRaises(ValueError):
            validate_action_decision(dict(value, action="PASS"), "OBS-002")

    def test_missing_reference_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            directory = root / "execution"
            directory.mkdir()
            entry = directory / "SKILL.md"
            entry.write_text("---\nname: execution\ndescription: Execute test\n---\n"
                             "Read [guide](references/execution-playbook.md).\n")
            with self.assertRaises(FileNotFoundError):
                load_skills(("execution",), "execution", root=root)
            refs = directory / "references"
            refs.mkdir()
            (refs / "execution-playbook.md").write_text("x" * 24001)
            with self.assertRaises(ValueError):
                load_skills(("execution",), "execution", root=root)

    def test_suspicion_recovery_including_partial_journal(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            attempt = run / "evidence" / "TC-001" / "attempt1"
            attempt.mkdir(parents=True)
            log = attempt / "agent-decisions.jsonl"
            rows = [{"observation_id":"OBS-001", "decision":{
                "uncertainty":"Unknown expiry rule", "observed":"Error displayed"}},
                    {"observation_id":"OBS-002", "decision":{
                "uncertainty":"", "observed":"Returned to form"}}]
            log.write_text("\n".join(json.dumps(x) for x in rows) + "\n{partial\n")
            doubts = collect_suspicions(run, attempt, "TC-001")
            self.assertEqual(len(doubts), 2)
            self.assertIn("OBS-001", doubts[0])
            self.assertIn("incomplete", doubts[1])
            self.assertIn("invalid", collect_suspicions(run, run, "TC-001")[0])


if __name__ == "__main__":
    unittest.main()
