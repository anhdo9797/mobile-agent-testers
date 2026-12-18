# V2.1 manual acceptance and benchmark

Do not merge solely because an offline suite passes. The branch must be
validated using a dedicated QA build/device and an authenticated local CLI.
The repository is public. Keep screenshots, historical bugs, account details,
test plans and benchmark labels outside the Git checkout.

## Development smoke vs. full acceptance
Quota enforcement is temporarily disabled by default for local development.
Run planning and device smoke tests without statusline/cache setup. Record
`DISABLED` in the evidence; this does not pass the quota gate or measure a quota
stop. To verify the quota-specific tests below, explicitly enable the guard
with real telemetry. The quota integration gate remains open before release.

## G0: local smoke (blocking for full acceptance)
1. Record OS, Python, Claude CLI version, ADB version, device serial, Android API,
   APK version/hash, model, and time. Run:
   - `python3 -m compileall -q harness tests`
   - `python3 -m unittest discover -s tests -v`
   - `python3 -m harness.cli doctor`
2. For quota acceptance only (deferred during development smoke), enable the
   guard and verify real quota telemetry for both configured windows. Configure a trusted
   independent provider, or an authorized separate Claude statusline session
   that actually receives fresh values. Statusline redraw is not a refresh.
   With no telemetry or stale telemetry, the run MUST pause, never assume 0%.
   Do not artificially supply quota to a real model session. The offline suite
   uses fake values and a dummy process only.
3. Log in to Claude normally; do not provide API keys to the harness. Run one
   planning invocation. Verify output JSON and the absence of filesystem,
   shell and MCP tool calls. If CLI flags are not supported, stop and report
   version; do not weaken permissions.
4. Run a simple single-case QA plan with known text/id selectors. Verify
   that the model receives a real image (stream-json image block) and UI nodes.
   Check action journal and evidence hash. Compare observed UI with actual device.
5. Confirm physical device is refused without configured allowlist and flag.
   Verify no wrong-device commands, state deletion or live payment/ad clicks.
6. For quota acceptance, verify quota pause report and optional resume using
   offline tests first.
   With actual telemetry, test stop >90% only if safely encountered, not by
   deliberately spending quota.

## G1/G2: knowledge and planning
- Import sanitized test cases and bugs with explicit mappings.
- Build index. Search the same feature in Vietnamese (with/without accents)
  and English. Check source IDs, ranking, aliases and matching decisions.
- Hide 5-10 old features, label expected cases/bugs independently; compute
  recall@30 and precision. Target recall >=80% on the held-out set.
- Verify independent plan-review.json and applicability.json. The planner
  must not require routine human approval, must explain rejected historical
  sources, and must put uncertain business rules in suspicions.md.
- Inspect boundary, invalid input, duplicate submit, lifecycle, layout,
  monetization and missing-fixture cases. Check quality, not raw case count.
- If a quota stop occurs between planning/review, resume using same run ID
  and unchanged inputs; planner draft should be retained.

## G3/G4: device execution and evidence
- Start with a dedicated emulator and synthetic data. Add a QA physical
  serial to config only after emulator smoke passes.
- Use same APK, fixture and known steps. Check precondition, each action,
  screenshot and XML pair, assertion, result, run checkpoint, and report.
- Inject invalid/missing evidence, wrong selector, wrong precondition and
  uncertain requirement in offline tests. No false PASS allowed.
- Verify that interrupted side-effecting cases are not silently repeated:
  they remain NEEDS_REVIEW; only remaining cases continue.
- Network/permission/monetization fault injection remains BLOCKED in this
  revision. Record these as coverage gaps; do not treat them as passing.

## G5: regression
- Only an independently supported UI contract with complete successful
  supported action mapping exports trace.json and regression-candidate.json.
- The candidate is NOT yet a confirmed regression test. Inspect each step
  and checkpoint and verify clearState is false.
- Prepare the same disposable QA fixture; connect ONLY the intended emulator,
  confirm the APK/package, install and pin ECR/Maestro per upstream docs.
- Validate/compile/replay using the upstream docs/replay.md workflow.
  Example only after explicit fixture preparation:
  `ANDROID_SERIAL=emulator-5554 python3 scripts/ecr_replay.py /private/attempt --ecr /local/ecr`
- Check replay.json, not just process exit (upstream returns 0 on some errors).
  Run at least 3 replays on unchanged build, then compare a known fixed/broken
  build. Do not promote any trace solely because its taps replayed.

## Compare three approaches
Use the same app builds, seed/fixture, device profiles and time/action
budget: A = Claude + ADB baseline, B = upstream Mobile Agent Testers,
C = V2.1 harness. The upstream demo-app/BUGS.md supplies 11 seeded bugs;
do NOT include the spoilers in the agents' prompts. A human adjudicates
findings and maps confirmed known bugs to stable IDs; novel confirmed
bugs are counted separately by findings precision, not known-bug recall.

Create a private JSON like:
```json
{
  "known_bug_ids": ["BUG-01", "BUG-02"],
  "risk_groups": ["happy", "negative", "edge", "layout"],
  "runs": [{
    "name": "C-harness",
    "elapsed_seconds": 120,
    "quota_before": {"five_hour": 20, "seven_day": 40},
    "quota_after": {"five_hour": 22, "seven_day": 41},
    "executed_risk_groups": ["happy", "edge"],
    "findings": [{"id": "F1", "verdict": "confirmed", "bug_id": "BUG-01"},
                 {"id": "F2", "verdict": "unreviewed"}],
    "adjudicated_cases": [{"harness_status": "PASS", "qc_status": "PASS"}],
    "notes": "Example only, not measured results"
  }]
}
```
Run `python3 -m harness.benchmark /private/labels.json`. Compare
known-bug recall, adjudicated precision, risk coverage, false PASS count,
elapsed time, token/usage logs, quota delta and unreviewed findings.
Targets: zero false PASS and wrong-device/payment incidents; >=80% precision,
>=90% applicable risk coverage and unchanged-build replay success as proposed
in the plan. No threshold is considered passed until measured.

## Still outstanding
- Real, continuously refreshed quota provider integration, authenticated
  CLI/vision and ADB smoke, full upstream test suite and benchmark.
- Controlled network/permission/monetization fixtures, lifecycle state setup,
  full persona application/restoration, independent business/visual oracle,
  confirmed-bug reproduction/promotion and multi-device cancellation.
- Codex/Antigravity/iOS/dashboard are deferred from V2.1 as agreed.
