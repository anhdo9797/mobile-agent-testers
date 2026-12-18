# Host contract and evidence design

## Present runtime schema
Group enum: happy, negative, edge, lifecycle, network, permission, layout, localization, accessibility, regression, monetization. Priority: P0, P1, P2. Map security/concurrency/data/performance to closest supported group and explain technique in title or steps; do not invent enums.

Supported UI actions: tap, double_tap, type (ASCII 1–120 allowed characters; append behavior), back, relaunch, wait (fixed duration), scroll_down, scroll_up. Supported assertions: text_present, text_absent, id_present, id_absent with exact value. The current validator checks hierarchy membership, not robust visual visibility. No native timer/count/DB/permission/network oracle, custom shell, or unverified system UI actions.

## Design contract
- Preconditions: known starting state (e.g. "Submit" node and synthetic form reset). precondition_assertions verify UI portion; don't claim hidden state is verified.
- One step contract per textual step: action, target/text (empty when not applicable), assertions (nonempty for deterministic case).
- Final assertions must measure the stated expected outcome, not arbitrary UI text.
- rule_quote must be exact current description text. source_refs are IDs of applicable candidates.
- If hidden prerequisites or side effects cannot be observed, set uncertainty and use exploratory status.
- Never use text_absent as proof of state when target screen could be different, loading, or tree incomplete. Pair with a relevant positive screen anchor.

## Evidence selection
| Claim | Minimum evidence |
|---|---|
| UI message appears after known action | before/after screenshot and XML, action record, relevant exact assertion |
| Disabled control or correct visible geometry | screenshot plus node properties; current exact-text oracle insufficient |
| Duplicate operation prevented | known starting count + independent final count (fixture required) |
| Correct 60-second expiry | controlled timestamp/clock + state; text alone insufficient |
| Crash | trace plus relevant process/log evidence; UI disappearance alone not proof |
| Layout clipping | screenshot with affected region, device dimensions, expected requirement; visual candidate only |
| Purchase/reward | authorized test transaction/callback and entitlement state, no real purchases |

Do not request unsupported tools from the model. The host has limited capabilities; report missing oracle as uncertainty.

## Sources
- Repository: harness/cli.py PLAN_TASK, harness/android.py assertion_result, harness/evidence.py validate_contracts at parent 1ceb017.
- UI Automator: https://developer.android.com/training/testing/other-components/ui-automator
- Agent Skills format: https://agentskills.io/specification
