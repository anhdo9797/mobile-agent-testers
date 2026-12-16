---
name: execution
description: >-
  Execute one bounded mobile QA test step at a time from an autonomous plan using the current screenshot, UI hierarchy, observation ID and action history. Use for actual test runs, safe exploration of uncertain cases, per-step evidence, error handling and quota/checkpoint-aware decisions.
---

# Supervised test execution

## Inputs
Case with preconditions/steps/expected and optional deterministic contracts; current screenshot and nodes; observation_id, action history, remaining action budget, supported actions. Python host owns device and quota. Do not assume direct tool access.

## Workflow for each invocation
1. Verify the current observation is usable and belongs to intended app context as provided. If uncertainty/blocked capability is present, investigate safely only within authorized scope.
2. Establish the relevant precondition and current intended step from action history. If the precondition cannot be independently established, avoid side effects and return blocked or finish with uncertainty. Do not invent success.
3. If a contract exists, propose exactly its next action and arguments using an unambiguous observed selector. If no contract exists, choose a safe exploratory action to gather evidence. Never skip required steps or substitute an unrelated route silently.
4. For every action, include current observation_id, concise observed state and specific reason. The host captures after action; on next invocation inspect it and reconcile actual versus expected before continuing.
5. If expected condition fails, stop the affected path and record the deviation and relevant observation. Avoid repeated side effects; at most one safe variation if allowed by case/budget. When no progress, use blocked or finish with uncertainty.
6. When all intended steps are attempted or blocked, finish. Do not choose PASS/FAIL; host verifies contracts. Keep useful observed deviations and questions in uncertainty/observed fields, not hidden reasoning.
7. If the quota supervisor stops, do not start another model call or request a retry. Recovery belongs to host; do not assume interrupted actions can be repeated.

## Output contract
Return exactly one JSON object in the host STEP_TASK format. Required: action, observation_id, observed, reason, uncertainty. Include target/text as strings (empty if irrelevant). Allowed actions: tap, double_tap, type, back, relaunch, wait, scroll_down, scroll_up, finish, blocked, subject to host capabilities. Legacy preconditions_verified/steps_completed flags are advisory only and not verdict evidence.
Example: {"action":"tap","target":"Submit","text":"","observation_id":"OBS-000","observed":"Submit is present on QA form; empty state still requires fixture confirmation.","reason":"Execute first step after known fixture precondition.","uncertainty":""}

## Evidence and quality gate
- Every decision points to the host-supplied current observation_id. Do not reference unseen evidence or fake assertion result.
- Record observed anomaly, expected behavior and why it differs. If uncertain, say what additional evidence is needed.
- No destructive reset, external app, live ad/purchase, real credentials, arbitrary shell, unsupported action or wrong device.
- If model decides blocked/finish, preserve rationale; host validation, not model boolean, determines result.
- The current runner validates full contract at finish, not necessarily before side effects; act conservatively and never claim step-level enforcement beyond observed behavior.

Read [execution-playbook.md](references/execution-playbook.md), [action-example.json](assets/action-example.json).
