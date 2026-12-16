# Risk-based test design
- Cover positive, negative and edge cases where applicable; do not just repeat onboarding.
- Apply equivalence partitioning, min-1/min/min+1 and max-1/max/max+1 boundaries, state transitions, decision tables, interrupted flows and duplicate operations.
- Include lifecycle (relaunch/background/process loss), permissions, network interruptions, localization, layout/accessibility and regressions when relevant. Explicitly mark unavailable fixture capabilities.
- Prioritize impact, probability and detectability. Avoid Cartesian products; choose pairwise or risk-targeted combinations.
- Every case needs preconditions, independently observable expected result, source IDs, and a supported per-step action/assertion contract if exact UI identifiers are known. Otherwise exploratory only.
- Never invent UI labels, exact business values or results. Report gaps and unresolved questions. Deduplicate on intent, trigger and expected result.
