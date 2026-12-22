---
name: habits
description: Engineering habits for debugging, refactoring, writing tests, planning multi-step edits, and checking work before saying a change is done. For projects with no working-habits skill of their own.
---

# Working habits

- **Prove it on the real artifact.** "It compiles" is not done. Run the changed test or screen and read the actual value. If a check fails, suspect how you observed it before the code.
- **Subtract before adding.** Remove dead code and stale lines first. Aim for the smallest change that solves it, with one source of truth per decision.
- **Fix the root cause.** Reproduce it before editing, then ask why until you reach the wrong decision. Afterwards rerun the same case and check what else uses the code you changed. If two tries at the same fix fail, the diagnosis is probably wrong, so go back to the evidence or report the blocker. A retry, clamp or swallowed error is a fix only when the state it handles is legitimate. Never skip or loosen a test to get a green run.
- **Test behaviour.** Assert what callers can observe, with the expected value taken from the requirement, never computed by the code under test.
- **Small verifiable steps.** Known good state, one change, run the check, then the next.
- **Encode a repeated lesson.** The second time the same instruction is needed, make it a test, lint, hook or script instead of more prose.
