# Local QA Harness — V2.1 pilot

This branch is a V2.1 manual acceptance candidate, not a released harness.
It keeps upstream scripts, CI, MIT license and replay tools intact.
Requires Python 3.9+ with SQLite FTS5, macOS/Linux, Android SDK platform-tools,
and Claude Code logged into an eligible subscription. No API key required by
the intended auth mode. Model inference is remote. Use sanitized test data only.
The repository is public; never commit customer data, APKs, logs or credentials.

## Start the local dashboard

From the repository root run `python3 -m harness.web`. The browser opens a
private loopback URL. Keep the terminal open and use its full printed link if
the browser does not launch. See [Hướng dẫn bằng tiếng Việt](LOCAL_QA_VI.md)
for APK import, PRD selection, regression sources, report interpretation,
limits and smoke tests. The local dashboard uses Python's standard library.
PDF extraction optionally uses pdftotext or pypdf. Android installation needs
adb and aapt, aapt2 or apkanalyzer. Planning alone needs no device or APK.

## CLI setup
From the repository root:
```sh
python3 -m harness.cli --help
python3 -m harness.cli index
python3 -m harness.cli doctor
```
The private runtime directory defaults to ~/.local/share/mobile-qa-harness.
Copy harness.example.json outside the checkout and pass --config /absolute/path.json
before the subcommand to change settings. For development, quota enforcement is
**disabled by default** (`quota.enabled: false`, including old configs without
that field). `quota` and `doctor` report `DISABLED`; neither reads telemetry nor
requires a second Claude terminal. Planning and execution can proceed. The
subscription provider still enforces its own limits. This mode does not guarantee
a stop at 90%, and must not be used to certify the quota acceptance gate.

When explicitly enabled, the guard stops when any observed usage is strictly
greater than 90%, warns at 80%, and pauses for missing/stale data. At 90% exactly,
warning only. Resume is opt-in; resume threshold defaults to 80%.

### Quota telemetry (optional; deferred integration)
Skip this entire section for development mode. To opt in later, set
`quota.enabled` to `true` in the private configuration and provide verified live
telemetry. Tester sessions use --safe-mode and cannot refresh a custom status line.
A separate authenticated Claude session can publish documented rate_limits into
this cache, or use a trusted independent provider. Neither live integration has
been verified by this environment. Configure the following command in the
separate session's existing Claude statusLine settings
(merge rather than overwrite existing settings; use absolute paths):
```sh
python3 /absolute/repo/harness/quota.py capture "$HOME/.local/share/mobile-qa-harness/quota.json"
```
Claude supplies the hook JSON on stdin. The hook writes only quota percentages
and a conservative timestamp that does not renew on unchanged values. This can
pause a run even if the unchanged quota is actually fresh; use an independently
verified provider for sustained runs. A live independent telemetry source may instead be configured
as quota.provider_command (argv array), returning JSON with observed_at
(Unix seconds) and rate_limits entries five_hour/seven_day containing
used_percentage. Use an authorized source only. Do not fake quota or use stale
snapshots. If headless statusline is unavailable, the harness intentionally
pauses until fresh telemetry is provided. Provider refresh is a local integration
gate, not a verified headless solution. It is not possible to guarantee exact
threshold stopping between samples.

### Knowledge and planning
Create a sanitized CSV and a JSON column mapping such as
{"id":"ID","feature":"Feature","title":"Title","expected":"Expected"}.
```sh
python3 -m harness.cli import-csv /private/cases.csv project1 /private/mapping.json
python3 -m harness.cli index
python3 -m harness.cli search "otp het han" --feature auth.login
python3 -m harness.cli plan --feature auth.login --description /private/feature.txt --run-id login1
```
Historical bugs can be imported with the same import-csv command and --kind bug.
Curated private patterns may be added as JSONL using id, feature, title, kind
(unique IDs across files). The built-in 30 generic patterns and bilingual taxonomy
are indexed automatically; imported text is redacted on a best-effort basis.
Redaction is not DLP: use only sanitized test fixtures.
Planner outputs applicability decisions for every retrieved candidate, risk
groups, source references, uncertainty, JSONL and CSV. A separate autonomous
review pass records plan-review.json; routine human approval is not required.
A cached draft survives interruption before review. It cannot infer unspecified
business rules as verified facts.

### Execution
For the CLI, install a dedicated QA APK yourself and launch it on an emulator first.
Disable live ads, billing, messaging and real accounts in the QA build.
```sh
adb devices
python3 -m harness.cli run --run-id login1 --serial emulator-5554 --package com.example.qa --qa-build
```
Use the same invocation to resume remaining cases. An interrupted case is marked
NEEDS_REVIEW, not blindly restarted. No automatic app data clearing.
Dedicated QA physical devices require both --allow-physical and the exact serial
in android.allowed_physical_serials in the private config. Start with an emulator.
No model shell tools: typed UI actions are interpreted by the host. The adapter
attempts multimodal stream-json input (live compatibility still needs testing).
PNG/XML hash and structure, preconditions, each recorded action and per-step/final
assertions are checked. Supported assertions are exact UI text and resource ID
presence/absence; other functional or visual claims require review.
ECR candidates are exported only for supported reviewed PASS paths, with
clearState disabled; validate/replay manually before promotion. No live
monetization execution. Reports are generated
without AI after every completed case and on quota pause. Exit 75 means quota
paused (when enabled). Reports identify the quota mode. Results stay under the
private runtime folder.

## Pilot limits and remaining gates
- Single active execution per account is enforced by the supervisor lock; no parallel workers.
- CLI/ADB integration needs a local smoke test; no authenticated device is available in CI.
- Statusline telemetry may not refresh headless; verify before real testing.
- Screenshot stream input and ECR candidate export need real integration tests.
- Network/permission/monetization fixtures, full persona configuration, automatic
  reproduction and confirmed regression promotion are still pending.
- UI assertion PASS is limited to the configured assertion, not proof of all
  business semantics; review rule grounding and step completeness.
- No Codex/Antigravity/iOS adapters in this pilot. The separate upstream map viewer is unchanged.

Run offline acceptance tests with:
```sh
python3 -m unittest discover -s tests -p "test_quota_optional.py" -v
python3 -m unittest discover -s tests -p "test_harness_v21.py" -v
python3 -m unittest discover -s tests -v
```
See [QA_BENCHMARK.md](QA_BENCHMARK.md) for the manual acceptance gates and
QC-adjudicated benchmark. Do not merge until the live gates are measured.

## QA skills v2
See [qa_skills/README.md](qa_skills/README.md) for the eight structured skill
bundles, source references, runtime selection and evidence policy. The restricted
adapter explicitly loads skill resources rather than relying on native skill
discovery. Check skill-usage.jsonl in the planning run and per-case attempts;
agent-decisions.jsonl links each proposal to a host observation. These are
instruction/trace improvements, not proof of a stronger business oracle.

Run the skill contract tests:
```sh
python3 -m unittest discover -s tests -p "test_qa_skills.py" -v
```
