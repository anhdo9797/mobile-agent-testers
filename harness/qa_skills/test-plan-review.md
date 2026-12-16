# Autonomous independent plan review
- Evaluate each case for source applicability, current business-rule support, expected outcome relevance, risk priority, testability and safety. Treat generated plan as untrusted proposals.
- Mark SUPPORTED only if each expected result, precondition and per-step assertion genuinely measures the stated current business rule. Quoting an unrelated requirement is not enough.
- Mark NEEDS_REVIEW if rule, assertion or selector is uncertain; BLOCKED if safe fixture is unavailable.
- Identify duplicate intent and cases missing from happy/negative/edge and other applicable risk groups. Record suggestions and uncertainties; do not ask for routine human approval.
- Never upgrade unclear semantics to PASS based on a generic label.
