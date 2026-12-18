# Android risk matrix (planning)

| Risk | Trigger / variation | Expected evidence | Present capability |
|---|---|---|---|
| Navigation | back, revisit screen, nested screen | screen anchor before/after | bounded back/scroll/tap |
| First launch | clean fixture vs relaunch | launch state, onboarding, build | relaunch only; no automatic clear |
| Lifecycle | interrupt, rotate, background, kill/recreate | state before/after, relevant lifecycle logs | relaunch only; other fixtures missing |
| Form/input | empty, invalid, min/max, rapid submit, keyboard | exact submitted data and resulting state | limited ASCII type; no clear/replace |
| Layout | small/large screen, IME, system inset, landscape | screenshot, dimensions, overlap/clip | current screen observation; no profile switching |
| Accessibility | labels, touch targets, large text, contrast | screenshot + semantics/density | visual review; upstream a11y helper not yet integrated |
| Localization | long strings, RTL, plural/date/currency | locale proof, screenshot, expected translation | no automatic locale fixture |
| Network | offline/slow/timeout, recovery | network fixture event plus response | BLOCKED |
| Permission | deny, grant, permanent denial, recovery | permission state + app response | BLOCKED |
| Crash/ANR | repeat bounded steps, process failure | process/log evidence plus screenshots | UI disappearance only; log oracle pending |

## Practical priority
Start with product's main task and failures that prevent it. Choose device variants by risk, not every combination. If current UI tree omits Canvas/WebView content, visual inspection may generate a candidate but cannot create a deterministic selector from a guessed coordinate. Do not tap outside verified app UI.

## Sources
- Activity lifecycle: https://developer.android.com/guide/components/activities/activity-lifecycle
- Permissions: https://developer.android.com/training/permissions/requesting
- Accessibility: https://developer.android.com/guide/topics/ui/accessibility/apps
- UI Automator: https://developer.android.com/training/testing/other-components/ui-automator
- Upstream AGENT_BRIEF.md, scripts/a11y.py, scripts/android/screen.py and personas.json (MIT). This matrix is adapted to the current bounded Harness, not a claim those upstream capabilities are wired.
