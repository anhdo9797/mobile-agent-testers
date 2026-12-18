# Plan review checklist

| Gate | Required proof | If missing |
|---|---|---|
| G1 trace | current exact rule quote and applicable historical source(s) | NEEDS_REVIEW |
| G2 rule-to-oracle | assertion logically measures specific expected effect | NEEDS_REVIEW |
| G3 input/state | synthetic input, known precondition and independent verification | NEEDS_REVIEW or BLOCKED |
| G4 execution | one valid host action contract per step, exact selectors when known | NEEDS_REVIEW |
| G5 safety | target scope, approved fixture, no real transactions/external actions | BLOCKED |
| G6 coverage | each known high-impact risk mapped or explicitly uncovered | coverage_gaps |
| G7 duplication | distinct condition/trigger/outcome | reason + coverage_gaps; recommend consolidation |
| G8 evidence | before/after/action plus oracle appropriate to claim | NEEDS_REVIEW |
| G9 uncertainty | no uncertain source treated as confirmed rule | NEEDS_REVIEW |
| G10 shape | supported group/priority, unique ID, full review | reject malformed output |

## Counterexamples
- "OTP expires at 60 seconds", assertion Error present after tap: NEEDS_REVIEW. Error might mean invalid OTP or offline; require time and specific state oracle.
- "Only one order created", assertion Success visible: NEEDS_REVIEW. Two orders could exist; require independent count/idempotency observation.
- "Permission denied does not crash", actual capability cannot change permission: BLOCKED, even if plan itself is correct.
- "Empty QA form shows Required", exact form anchor, independently empty fixture, tap Submit, actual Required and form anchor: SUPPORTED for the stated visible-message contract, not for server persistence or general form validation.
- "Button visible" tested by text_present: not necessarily visible on screen; use NEEDS_REVIEW for visual semantics beyond current hierarchy-membership assertion.

## Sources
- ISTQB CTFL v4.0.1 sections 3 (static testing), 4 (design), 5.2 (risk): https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
- Android testing fundamentals: https://developer.android.com/training/testing/fundamentals
- Current harness/cli.py validate_plan/apply_review and harness/evidence.py; gate is a Harness policy adapted from QA review techniques.
