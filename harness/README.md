# Local QA Harness — V2.1 pilot

This additive pilot keeps upstream scripts, CI, MIT license and replay tools intact.
Requires Python 3.9+ with SQLite FTS5, macOS/Linux, Android SDK platform-tools,
and Claude Code logged into an eligible subscription. No API key required by
the intended auth mode. Model inference is remote. Use sanitized test data only.
The repository is public; never commit customer data, APKs, logs or credentials.

## Setup
From the repository root:
```sh
python3 -m harness.cli --help
python3 -m harness.cli index
python3 -m harness.cli quota
```
The private runtime directory defaults to ~/.local/share/mobile-qa-harness.
Copy harness.example.json outside the checkout and pass --config /absolute/path.json
before the subcommand to change settings. Default stops when any observed usage
is strictly greater than 90%, warns at 80%, and pauses for missing/stale data.
At 90% exactly, warning only. Resume is opt-in; resume threshold defaults to 80%.

### Quota telemetry (mandatory)
The documented Claude statusline hook can publish rate_limits into the cache.
Configure the following command in the user's existing Claude statusLine settings
(merge rather than overwrite existing settings; use absolute paths):
```sh
python3 /absolute/repo/harness/quota.py capture "$HOME/.local/share/mobile-qa-harness/quota.json"
```
Claude supplies the hook JSON on stdin. The hook writes only quota percentages
and a timestamp. A live independent telemetry source may instead be configured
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
Historical bugs and curated patterns may be added as JSONL files in the private
kb folder using id, feature, title, kind fields (unique IDs across files).
Planner outputs applicability decisions for every retrieved candidate, risk
groups, source references, uncertainty, JSONL and CSV. It proceeds without human
approval. It cannot infer unspecified business rules as verified facts.

### Execution
Install a dedicated QA APK yourself and launch it on an emulator first.
Disable live ads, billing, messaging and real accounts in the QA build.
```sh
adb devices
python3 -m harness.cli run --run-id login1 --serial emulator-5554 --package com.example.qa --qa-build
```
Use the same invocation to resume. An interrupted case is restarted from app
relaunch, NOT from a verified clean fixture. No automatic app data clearing.
Physical devices are not recommended until a dedicated fixture is verified.
No model shell tools: typed UI actions are interpreted by the host. The pilot
uses UI hierarchy for decisions and captures screenshots as evidence. Supported
assertions are exact UI text and resource ID presence/absence. Other functional
claims require review. No live monetization execution. Reports are generated
without AI after every completed case and on quota pause. Exit 75 means quota
paused. Results stay under the private runtime folder.

## Pilot limits and remaining gates
- Single active execution per account is enforced by the supervisor lock; no parallel workers.
- CLI/ADB integration needs a local smoke test; no authenticated device is available in CI.
- Statusline telemetry may not refresh headless; verify before real testing.
- No full screenshot vision, network/permission fault injection, state fixtures,
  automatic bug reproduction, ECR-to-case regression integration or promotion yet.
- UI assertion PASS is limited to the configured assertion, not proof of all
  business semantics; review rule grounding and step completeness.
- No Codex/Antigravity/iOS adapters or new dashboard in this pilot.

Run unit tests with python3 -m unittest discover -s tests -p 'test_local_harness.py' -v.
