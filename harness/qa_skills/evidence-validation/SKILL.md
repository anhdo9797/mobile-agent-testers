---
name: evidence-validation
description: >-
  Choose and critically assess QA evidence and test oracles for mobile planning, review and execution. Use whenever a case needs a PASS/FAIL decision, an uncertain rule, screenshot, UI hierarchy, action trace, timing, business state, or suspected false positive.
---

# Evidence and oracle validation

## Inputs
Planned rule/expected outcome, relevant case, current observation(s), host action and assertion capability. During planning/review, evidence is REQUIRED or PLANNED only; no actual result exists.

## Workflow
1. Classify the claim: visible UI, hierarchy membership, action execution, persisted/business state, time, visual/a11y, crash, billing/reward. Choose the minimum sufficient oracle using [evidence matrix](references/oracles.md).
2. Verify traceability: rule/source -> case -> precondition -> action -> post-observation -> assertion. Use observation_id supplied by host, never invent filenames, hashes, timestamps or logs.
3. Check actual versus expected. Look for alternatives: wrong screen, stale observation, generic error, hidden/off-screen node, loading, duplicated operation, stale cache. If an alternative is compatible with evidence, the claim is not established.
4. For action proposals, describe only current observation and why the action follows. A future screenshot cannot be used as proof before host capture.
5. On finish, report unresolved uncertainty in the host action output. Do not return PASS/FAIL from the model. Host independently evaluates available deterministic UI contract and artifact integrity.
6. For manual review, distinguish verified deviation, suspected bug, blocked capability and infrastructure error. A screenshot alone cannot confirm underlying data/financial logic.

## Hard gates
- No PASS from agent self-attestation, missing/corrupt evidence, unverified precondition, unsupported oracle, ambiguous business rule or unrelated assertion.
- A valid hash authenticates file consistency, not truth or freshness of the scene. Identical pre/post state may be valid for no-change tests, but capture IDs/action sequence must still be distinct.
- The existing exact text/id checker is hierarchy membership, not proof of geometry, visible pixels, state count or semantic correctness. Do not claim stronger validation than implemented.
- Every uncertainty/observed deviation must survive in the action decision log or suspicion report. Do not label a finding confirmed without reproduction or equivalent independent adjudication.
- No private data in exported evidence; image redaction is not implemented in the current host, so only approved synthetic QA screens may be supplied.

Read [oracles.md](references/oracles.md) for evidence selection and status semantics.

See [synthetic output example](assets/evidence-example.json) for an illustrative artifact. In Harness runtime, keep the phase's exact host JSON contract; the example is not captured evidence.
