# Reproduction triage

| Outcome | Conditions |
|---|---|
| reproduced | same symptom and rule deviation, supported observation/oracle, known relevant steps |
| not_reproduced | all required steps and preconditions established, observed expected outcome |
| unclear | missing precondition, capability, evidence, ambiguous rule or different symptom |

Severity: blocker = primary QA task impossible/data loss/unsafe consequence; major = important function incorrect; minor = nonblocking functional/UI problem; cosmetic = presentation only. Severity is impact, not confidence. Do not inflate repeated copies of the same symptom into different bugs.

For deterministic regression, retain the action trace plus the expected assertion (and failed observation for bug reproduction), verify the safe fixture, validate/replay with ECR/Maestro separately. A path that replays taps without oracle is not a verified regression. Current exporter only produces supported PASS candidates; FAIL trace promotion and automated reproduction remain pending.

## Example
Old double-submit bug: plan expected one item, observed two visible rows. The visible rows suggest duplication but may be UI duplicate rendering. Mark suspected until independent state count or reproduction is available. A second screenshot of same screen is not a second reproduction.

## Sources
- Upstream AGENT_BRIEF.md, briefs/reproduce.md, docs/replay.md (MIT, same repository); adapt bounded reproduction and evidence requirements.
- ISTQB CTFL v4.0.1 section 5.5 defect management: https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
- Repository harness/regression.py current candidate-only behavior.
