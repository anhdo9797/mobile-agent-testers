# Monetization scenarios and evidence

| Area | Variants | Expected/oracle design | Required evidence |
|---|---|---|---|
| App Open | cold start, foreground return, repeat resume, load error | obey current cooldown and primary-flow rule | lifecycle times + test ad events |
| Interstitial | eligible trigger, close, back, no-fill, repeated navigation | no duplicate display, correct destination | before/after UI + display/close callbacks |
| Rewarded | complete, early close, error, retry, duplicate callback | reward exactly per approved rule | test callback + independent balance/reward count |
| Banner/native | small/large viewport, no-fill, retry, scroll | no overlap; graceful fallback | screenshot/layout + load state |
| Mediation | each configured network, no-fill, fallback | test-only traffic and valid fallback | verified per-network test configuration + adapter response |
| Consent/UMP | configured test region, allow/deny/dismiss, reopen privacy options | follow configured consent state and request rule | consent state + test request trace, not only dialog |
| Paywall | monthly/yearly offer, eligible/ineligible trial, localization | correct displayed terms per configured offer | source offer data + screen |
| Billing | approved/declined/canceled/pending, duplicate attempt | no premature or duplicate entitlement | test purchase state + entitlement oracle |
| Subscription | renewal, expiry, cancellation, restore, relaunch | entitlement follows configured lifecycle | test account + purchase/entitlement state |
| Premium and ads | entitled/not entitled, restore, expiry, offline | suppression according to current rules | entitlement state + test ad request/display evidence |

## Fixture guard
Use dedicated QA package, synthetic user and explicitly configured test instruments. Google Play test tracks may still charge non-license testers. For AdMob use demo/test units or verified test devices; mediated networks require their own test setup. Do not click live ads or use real purchase methods. A production-looking UI is not proof of test mode.

Current Harness: monetization group is blocked, no event/entitlement oracle. These rows are planning and manual fixture requirements, not executable actions. If an app has mock settings, the operator must implement/verify a capability contract before automatic execution.

## References
- AdMob test ads and mediation: https://developers.google.com/admob/android/test-ads
- UMP SDK: https://developers.google.com/admob/android/privacy
- Google Play Billing test environment: https://developer.android.com/google/play/billing/test/setup
- Billing test integration: https://developer.android.com/google/play/billing/test
- Subscription and pending transaction tests: https://developer.android.com/google/play/billing/test/subscriptions
- These are platform guidance; use current product requirements for prices, trial days, frequency and entitlement behavior.
