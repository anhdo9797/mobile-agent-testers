# Monetization planning
- Include App Open, interstitial, rewarded, banner/native, no-fill, frequency, resume, consent, premium entitlement, duplicate purchase, cancel/decline/pending/restore/expiry scenarios when applicable.
- Only test verified test ads and mock/test billing in dedicated QA builds; never click live ads or authorize real payments.
- Check overlay dismissal, correct reward once, no reward on cancel, premium suppresses ads, failure/loading paths and state after relaunch.
- Monetary and ad-integrated execution requires dedicated verified fixtures. Mark unavailable cases BLOCKED; never bypass this with an alternative label.
