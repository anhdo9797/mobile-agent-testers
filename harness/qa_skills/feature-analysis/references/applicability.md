# Applicability decision guide

## Decision matrix
| Condition | Decision | Next action |
|---|---|---|
| Same intended behavior, preconditions and applicable rule | MATCH | Reuse intent; adapt concrete UI/data to current app |
| Same risk but rule, actor, state or interface differs | PARTIAL_MATCH | State differences and regenerate affected steps/oracles |
| Different feature intent or explicitly excluded scope | NOT_MATCH | Record why; do not cite as a reused case |
| Evidence missing/conflicting, or only a vague symptom matches | UNCERTAIN | Retrieve/inspect available current context, propose safe exploratory check, record question |

A historical bug may be relevant even when the UI is different. A similar error string may be unrelated. Prefer causal test intent (e.g. idempotency) over keyword overlap. Assess applicability separately from executability: a relevant permission test may be BLOCKED because the fixture is unavailable.

## Source precedence
1. Explicit current approved rule/AC.
2. Current design and source behavior (distinguish intention from implementation).
3. Current QA observation, with build/device context.
4. Historical cases and bug records.
5. Generic platform/test-design heuristic.

If levels 1–2 conflict, record both and do not select the convenient one. Neither historical values nor observed implementation alone establish intended behavior.

## Examples
- Old "monthly plan 3-day trial"; new context says trial only for eligible accounts: PARTIAL_MATCH. Create eligible and ineligible partitions; do not assume 3 days if absent.
- Old crash when microphone permission denied; current app records audio: MATCH as a risk, not as proof of current crash. Plan with permission fixture; currently blocked if unavailable.
- Old Android rotation issue; current feature is a server-only batch with no UI: NOT_MATCH for this scope.
- Old double-submit creates two orders; new save button semantics unknown: UNCERTAIN. Inspect safe QA behavior, record observed duplicates, do not assert exactly-one as product rule without support.

## Sources
- ISTQB CTFL v4.0.1, sections 4.2, 4.4, 5.2: https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
- Android testing fundamentals: https://developer.android.com/training/testing/fundamentals
- Repository baseline: AGENT_BRIEF.md and harness/knowledge.py, at parent commit 1ceb017. These explain current persona-oriented testing and retrieval; the decision matrix above is Harness-specific original guidance.
