"""Offline benchmark from QC-adjudicated findings, not model self-grading."""
import argparse
import json
from pathlib import Path


def ratio(n, d):
    return round(n / d, 4) if d else None


def evaluate(spec):
    gold = set(spec["known_bug_ids"])
    expected = set(spec.get("risk_groups", []))
    if len(gold) != len(spec["known_bug_ids"]):
        raise ValueError("Duplicate ground-truth bug ID")
    result = []
    for run in spec["runs"]:
        ids, findings = set(), []
        for finding in run["findings"]:
            if finding["id"] in ids or finding["verdict"] not in ("confirmed", "false_positive", "unreviewed"):
                raise ValueError("Duplicate finding or invalid QC verdict")
            ids.add(finding["id"])
            findings.append(finding)
        confirmed = [f for f in findings if f["verdict"] == "confirmed"]
        false = [f for f in findings if f["verdict"] == "false_positive"]
        unknown = [f for f in findings if f["verdict"] == "unreviewed"]
        found = {f.get("bug_id") for f in confirmed if f.get("bug_id") in gold}
        covered = set(run.get("executed_risk_groups", [])) & expected
        cases = run.get("adjudicated_cases", [])
        passes = [c for c in cases if c["harness_status"] == "PASS"]
        bad_passes = [c for c in passes if c["qc_status"] != "PASS"]
        result.append({"name": run["name"], "known_bugs_detected": len(found),
                       "known_bug_recall": ratio(len(found), len(gold)),
                       "missing_known_bugs": sorted(gold - found),
                       "confirmed_findings": len(confirmed), "false_positives": len(false),
                       "unreviewed_findings": len(unknown),
                       "adjudicated_precision": ratio(len(confirmed), len(confirmed) + len(false)),
                       "risk_coverage": ratio(len(covered), len(expected)),
                       "false_passes": len(bad_passes),
                       "adjudicated_passes": len(passes),
                       "elapsed_seconds": run.get("elapsed_seconds"),
                       "quota_before": run.get("quota_before"),
                       "quota_after": run.get("quota_after"),
                       "notes": run.get("notes", "")})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manual_labels", help="Private JSON file following docs/QA_BENCHMARK.md")
    args = p.parse_args()
    spec = json.loads(Path(args.manual_labels).read_text(encoding="utf-8"))
    print(json.dumps(evaluate(spec), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
