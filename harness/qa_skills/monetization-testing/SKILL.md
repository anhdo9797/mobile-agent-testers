---
name: monetization-testing
description: >-
  Design safe mobile monetization QA for AdMob ads, mediation, UMP consent, Google Play Billing, IAP, subscription trial, renewal, pending purchase, cancellation, restore and entitlement. Use during planning or reviewing monetization-related cases; execute only with verified mock/test fixtures and supported capabilities.
---

# Monetization QA

## Inputs
Current product rules for ad frequency/placement/reward, subscription offers/eligibility and entitlement; app build, test ad mode, mediation configuration, license tester or mock billing fixture, consent region/setup. Missing rule or fixture is explicit uncertainty or BLOCKED, not permission to use production.

## Workflow
1. Identify integration and exact scope: app open/interstitial/banner/native/rewarded, consent, purchase, subscription, restore, premium suppression. Read [scenario and oracle matrix](references/scenarios.md).
2. Enumerate state/condition transitions: ad load success/no-fill/error/timeout, display/close, rewarded completed/early close; purchase initiation/pending/decline/purchased, entitlement change and relaunch.
3. Derive decision rows for eligibility, trial, premium, connectivity, consent and lifecycle. Use product-specific thresholds only from current rules.
4. Select fixtures: mock for deterministic error and state edges; verified Google test ad/test billing for integration. A test track alone does not guarantee a free transaction. For mediation each network must be test-enabled.
5. Require independent event/state evidence: screenshot for UI, fixture request/callback/transaction state and entitlement/reward count for functional claims.
6. Include all applicable cases in plan with group monetization. Current Harness has NO verified monetization fixture and blocks this group. Keep those cases planned/blocked; never rename the group to execute them indirectly.

## Output and evidence
Use host case schema. List expected state, required test fixture and observable evidence in expected/preconditions/uncertainty. Distinguish observed ad UI from proof of an SDK request or rewarded callback. For missing capability, record coverage gap. No live ads, real payments, real accounts, production tokens or purchase confirmation.

## Quality gate
- Correct test environment and current rule established before any proposed execution.
- Include decline/pending/cancel/no-fill/duplicate/relaunch when applicable, not just purchase success.
- Premium/no-ads, trial eligibility and restore checked with explicit state oracle.
- No claim that screenshot alone establishes payment, consent, reward or billing entitlement.
- No external Google Play dialog action by current restricted runner.

Read [scenarios.md](references/scenarios.md) for detailed test rows and authoritative sources.

See [synthetic output example](assets/monetization-case-example.json) for an illustrative artifact. In Harness runtime, keep the phase's exact host JSON contract; the example is not captured evidence.
