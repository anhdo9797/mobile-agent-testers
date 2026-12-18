# Bounded Android action playbook (execution)

| Observation | Next action | Stop condition |
|---|---|---|
| Unique matching enabled target, expected screen | tap exact selector | no unambiguous target |
| Focused field and approved ASCII synthetic input | type allowed text; inspect actual | unsupported characters/length or field already has unknown contents |
| Loading after action | one bounded wait; inspect next snapshot | repeated no progress within case budget |
| Desired content below current viewport | scroll_down/up; inspect | no progress or target absent |
| Relaunch is explicit case step | relaunch; verify expected screen | state change requires destructive reset |
| System permission/payment dialog, external package | blocked with reason | do not attempt external system action |
| Suspected visual bug | report current observation; choose safe next step or finish with uncertainty | no independent oracle or fixture |

Type appends with current gateway; do not assume clearing, Unicode, clipboard or long text support. The fixed double_tap action is allowed only for disposable QA actions with no payment/live side effects. No arbitrary coordinates, arbitrary shell, URL navigation or app settings commands.

Capture screenshot/UI hierarchy before and after each actual action by host. If focus changed unexpectedly, stop safely and report. Current gateway does not guarantee target refresh; prefer deterministic stable targets and avoid transitions with likely stale state.

Sources: harness/android.py (bounded gateway), harness/cli.py STEP_TASK; upstream AGENT_BRIEF.md (observe after each action, change one variable when blocked); https://developer.android.com/training/testing/other-components/ui-automator
