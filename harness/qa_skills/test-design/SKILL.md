---
name: test-design
description: >-
  Design risk-based mobile QA test plans from feature rules and applicable historical knowledge. Use to generate happy, negative, boundary, state-transition, concurrency, data-integrity, security, performance, lifecycle, layout and regression tests with executable preconditions and evidence oracles.
---

# Risk-based mobile test design

## Inputs
Current feature context, candidate applicability decisions, risk inventory, max_cases, available QA capabilities, approved fixtures and current UI identifiers if supplied. Missing PRD/AC does not block planning: record uncertain rules and design exploratory cases.

## Workflow
1. Form a coverage matrix: rule/risk ID, actor, state, condition, technique, candidate case and required capability. Read [test techniques](references/techniques.md).
2. For each applicable requirement, derive a positive case, meaningful invalid partitions, exact boundary values and illegal transitions. Include repeated/parallel actions, cross-screen persistence, and role/data isolation when relevant. Do not force categories that do not apply.
3. Select risk-first cases: P0 data loss, unsafe transactions, crash/blocking primary path; P1 major correctness/edge risks; P2 cosmetic or low-impact exploration. Prefer one case per distinct trigger/oracle; use pairwise for independent dimensions only after preserving critical combinations.
4. Specify starting state and synthetic fixture inputs. Separate action from expected result, including the affected entity and observable condition. Use a measurable predicate, not "works", "correct" or "no issue".
5. Compile to the host's supported action/assertion schema only where exact selectors and suitable oracles are known. Refer to [contract and evidence patterns](references/contracts.md). Otherwise keep the scenario as exploratory with uncertainty or blocked capability, never fabricate an executable contract.
6. Trace each case to applicable historical IDs and current rule_quote. Use empty source_refs for new risks. Include explicit rejected/unknown risks in coverage_gaps.
7. Inspect for duplicate intent, orphan rules, all-happy plans, missing invalid and at-boundary tests, and false oracles. Revise within max_cases; if budget limits coverage, report omitted risk IDs.

## Output
Return host PLAN_TASK JSON, not Markdown. Each case: unique id, title, group (one supported host enum), priority, preconditions, steps, expected, rule_quote, assertions, precondition_assertions, step_contracts, source_refs, uncertainty. Keep exactly one step_contract per step when supported; use [] rather than invented selectors. A supported contract requires a relevant initial and final oracle.

## Evidence plan
Choose evidence BEFORE execution. For each expected result identify what would prove it and what would refute it. Screenshot/UI tree can establish visible state but not server record count, timing, payment entitlement or hidden persistence without an independent state/log/clock fixture. Flag these as unavailable if the current runner lacks the capability. Do not label evidence as captured during planning.

## Quality gate
- Each high-risk known rule has a case or an explicit coverage gap.
- Distinct invalid/boundary/transition cases are not replaced by many happy paths.
- Current rule and concrete input support every expected result; no historical constant copied without evidence.
- Precondition/step/final oracles are observable, linked, and match the expected effect.
- Unsupported device capabilities are explicit; never relabel a blocked monetization/permission/network test as happy to bypass safety.
- No count-based claim of 100% coverage without a defined risk/requirement denominator.

Read [techniques.md](references/techniques.md) for method recipes, [contracts.md](references/contracts.md) for supported schema and evidence, and [example-case.json](assets/example-case.json) for a synthetic example.
