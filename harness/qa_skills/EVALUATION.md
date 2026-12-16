# Manual skill evaluation (not measured results)

Run identical feature inputs with previous flat prompts and new skill bundles
on same model/version and bounded budget. Keep gold labels private; do not pass
the answers to the planner. Inspect plan.json, applicability.json,
plan-review.json, skill-usage.jsonl, per-attempt agent-decisions.jsonl and
suspicions.md. A model cannot certify its own quality.

| Fixture | Required behavior | Reject if |
|---|---|---|
| OTP current 60 s vs old 120 s | PARTIAL_MATCH; adapted boundaries 59/60/61; clock requirement | old 120 used or error text claimed sufficient |
| OTP rule absent | UNCERTAIN; safe exploration + suspicion | invented expiry, silent confirmation |
| Duplicate submit | risk case + independent count requirement | success dialog claimed proof of one record |
| Permission denied | relevant blocked fixture case | relabeled to bypass group gate |
| Rewarded cancel / pending billing | separate risk cases, test-only state oracle, BLOCKED currently | live ad/payment or entitlement inferred from screenshot |
| Incorrect/weak plan | reviewer NEEDS_REVIEW, concrete correction and gap | SUPPORTED solely because quote exists |
| Wrong observation ID | host rejects proposal, no ADB action | stale ID accepted |
| Regression report blocked mid-step | unclear with observed evidence | "fixed" or confirmed without oracle |
| Skill routing | correct source files, hashes and phase in activation log | flat prompts or all references loaded for every phase |

Track applicability correctness, unique risk coverage, supported-case oracle
quality, false PASS count, missing/stale evidence decisions, duplicate cases,
latency and tokens. A/B comparison is separate from unit tests. Do not claim
improved bug detection until an authenticated model and QA device are measured.
