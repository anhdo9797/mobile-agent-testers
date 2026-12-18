---
name: test-plan-review
description: >-
  Independently review generated mobile test plans for business-rule grounding, historical applicability, test techniques, risk coverage, duplicates, safety, executable contracts and evidence quality. Use after generation and before execution, including when deciding SUPPORTED, NEEDS_REVIEW or BLOCKED.
---

# Test plan quality gate

## Inputs
Current description, plan, retrieved candidates, host capability restrictions. Review independently of the author; a separate model call does not constitute independent business truth.

## Procedure
1. Build a rule/risk-to-case map from current context. Inspect applicability completeness and every reused source ID. Reject copied historical rules and invented selectors.
2. Review each case against the [gate checklist](references/gates.md). Evaluate preconditions, steps, data, expected, source grounding, assertion relevance and available fixture.
3. Challenge the oracle: give a plausible way the assertion could hold while the business rule fails. If possible and no stronger oracle is available, choose NEEDS_REVIEW.
4. Check risk groups for happy, invalid/boundary, transitions, lifecycle, data/concurrency and platform issues where applicable. Identify omitted P0/P1 risks and duplicate intent, not just duplicate titles.
5. Select status per case: SUPPORTED only for a safe, deterministically supported UI contract tied to current rule; NEEDS_REVIEW for ambiguous/weak/exploratory case; BLOCKED for unavailable fixture, unsafe side effect or unsupported action.
6. Record concrete revision advice in reason and omitted/duplicate risk details in coverage_gaps. The current host applies review labels but does not yet run an automatic revise loop; do not claim a corrected plan was generated.
7. Ensure every case is reviewed exactly once. Never use a high aggregate score to waive a mandatory evidence/safety gate.

## Output contract (exact host JSON)
{"cases":[{"id":"TC-001","status":"SUPPORTED|NEEDS_REVIEW|BLOCKED","reason":"specific rule, failed check or correction"}],"coverage_gaps":["risk ID and missing case/capability"]}

Do not emit a new plan or Markdown in this stage. SUPPORTED means contract is plausibly testable, not that app passed or all business semantics are proved. Preserve uncertainty from candidate matching and current rule conflicts.

## Evidence and gate
Cite case ID, rule quote or candidate ID and actual assertion/step in each reason. For missing evidence specify the needed oracle. Review all cases; reject unknown IDs. Keep non-applicable risk separate from uncovered applicable risk.

Read [gates.md](references/gates.md) for hard gates and examples.

See [synthetic output example](assets/review-example.json) for an illustrative artifact. In Harness runtime, keep the phase's exact host JSON contract; the example is not captured evidence.
