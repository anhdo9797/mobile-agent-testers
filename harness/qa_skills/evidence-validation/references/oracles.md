# Evidence matrix and verdict semantics

| Claim | Appropriate oracle | Insufficient evidence |
|---|---|---|
| Exact text/id exists in target hierarchy | valid fresh XML with target package, action context, exact expected value | text in previous screen or another package |
| User can see/interact with control | screenshot + relevant bounds/visibility/enabled, verified target | text_present alone |
| Action applied | host action result + pre/post observation + state change | model says "I tapped" |
| No duplicate data | independently observed entity/request count | success dialog |
| Time boundary | controlled clock/time measurements + condition | wall-clock guess or generic error |
| State persisted | known saved state + relaunch/read-back | same screen before relaunch |
| Layout defect | screen image, affected element/region and device context | hierarchy alone |
| Crash | relevant log/process evidence linked to action | disappearance alone |
| Purchase/reward/consent | test fixture event/transaction + entitlement/reward/consent state | paywall screenshot |
| Access boundary | authorized QA fixture, attempted forbidden operation and observed denied/no data change | generic error |

## Status
SUPPORTED at plan review is not PASS. PASS = host checks relevant deterministic contract, with required evidence. FAIL = independently observed deviation of supported contract, a bug candidate pending reproduction/QC. BLOCKED = missing capability/precondition or unsafe action. NEEDS_REVIEW = uncertainty/inadequate oracle/evidence. ERROR = tooling/runtime failure. NOT_RUN = no attempt. Quota stop preserves partial evidence; never issue a model call to finish the report.

## Review examples
1. Current observation OBS-003 shows Required message. Claim "validation message shown" may be testable. Claim "all invalid input is rejected" is broader and unsupported.
2. Error appears after login; the cause could be network, expired token or invalid credential. Record exact visible result, not causal root cause without evidence.
3. Same screenshot content before/after a blocked action can be valid only if separately captured with trusted sequence; reusing the same artifact is not proof.
4. A screenshot of a clipped button is a visual finding; cite screenshot ID and device. Do not convert a visual opinion to a deterministic UI PASS.

## Sources
- Repository harness/evidence.py and harness/android.py, parent 1ceb017.
- Upstream AGENT_BRIEF.md requires screenshots per action and reproducible evidence.
- ISTQB CTFL v4.0.1 sections 1.4, 4, 5.5: https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
- UI Automator: https://developer.android.com/training/testing/other-components/ui-automator
