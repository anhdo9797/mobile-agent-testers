"""Export reviewed local action paths via the upstream ECR compiler.

Candidates are NOT confirmed regression tests until validated and replayed on
an explicitly prepared QA fixture. Never auto-clear app state.
"""
import datetime
import json
from pathlib import Path

from scripts import ecr_trace
from .quota import atomic_json

SUPPORTED_ACTIONS = {"tap", "type", "back", "scroll_up", "scroll_down"}


def checkpoints(assertions, prefix, observed="held"):
    result = []
    for i, a in enumerate(assertions or []):
        if not isinstance(a, dict) or a.get("kind") not in (
                "text_present", "text_absent", "id_present", "id_absent"):
            raise ValueError("Unsupported ECR assertion")
        kind, value = a["kind"], a.get("value")
        if not isinstance(value, str) or not value:
            raise ValueError("Missing assertion value")
        result.append({"id": "%s-%s" % (prefix, i+1),
                       "check": {"kind": "notVisible" if kind.endswith("_absent") else "visible",
                                 "target": {"id" if kind.startswith("id_") else "text": value}},
                       "observed": observed})
    return result


def export_candidate(attempt, case, package, events, status, persona=None):
    attempt = Path(attempt)
    if status != "PASS" or not events:
        return "not_verified"
    if any(e["action"].get("action") not in SUPPORTED_ACTIONS for e in events):
        return "unsupported_actions"
    log = attempt / "actions.tsv"
    if not log.exists():
        return "missing_log"
    person = persona or {"id": "local-qa", "profile": "Dedicated QA device",
                         "goal": case["title"]}
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    trace, values, skipped = ecr_trace.build(log.read_text(encoding="utf-8").splitlines(),
                                             person, package, now)
    steps = trace["steps"]
    # One ECR action per recorded host action; reject lossy compilation.
    if skipped or len(steps) != len(events) + 1:
        return "lossy_trace"
    if any(s["action"].get("kind") == "launchApp" and s["action"].get("appId") != package
           for s in steps):
        return "foreign_package"
    for step in steps:
        if step["action"].get("kind") == "launchApp":
            step["action"]["clearState"] = False
    steps[0]["checkpoints"] = checkpoints(case.get("precondition_assertions"), "pre")
    for i, contract in enumerate(case["step_contracts"], 1):
        steps[i]["checkpoints"] = checkpoints(contract["assertions"], "step-%s" % i)
    steps[-1]["checkpoints"].extend(checkpoints(case["assertions"], "final"))
    atomic_json(attempt / "trace.json", trace)
    atomic_json(attempt / "trace.params.json", values)
    atomic_json(attempt / "regression-candidate.json", {
        "case_id": case["id"], "status": "CANDIDATE", "requires_fixture": True,
        "requires_ecr_validation": True, "requires_replay": True,
        "note": "Do not publish trace/params or run against production data"})
    return "candidate"
