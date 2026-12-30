---
name: delegation
description: Choose roles and limit context for features, audits and long builds. Use before delegating. Follow project-specific instructions first.
---

# Delegation

Work directly for small edits, targeted searches and short checks. Delegate only when authorized and the saved work outweighs a new agent's startup cost. Keep decisions and final accountability in the main session.

## OpenCode

Use `explore` for broad searches, `ui-ux` for interface work and `test-manager` for coverage or failure investigation. Give `gate` one exact check. Reserve `architect` and `debugger` for hard decisions and elusive failures. Use `reviewer` for a scoped diff and `docs-writer` for a finished change. If a model is unavailable, continue directly and disclose the skipped role.

## Codex

Use the current session for matching roles. If custom agents or models are unavailable, continue directly.

- Routine tasks stay in one session. Prefer Sol when choosing the initial model.
- Features get a brief Astra plan, one Sol builder and one Astra review of the actual diff. Use the read-only planner or reviewer only for a missing role or an explicitly requested independent check. If Sol coordinates, implement directly.
- For complex features, split only genuinely independent work with disjoint write paths. Default to two concurrent workers at most. Integrate before reviewing.
- For security, migrations and irreversible changes, keep risk decisions with Astra. Delegate bounded edits only after defining invariants and rollback checks.
- For broad audits, scope Sol scouts to separate areas. Let Astra verify high-impact findings and combine duplicates.

## Context budget

- Give each worker the goal, paths, constraints and acceptance check. Prefer a fresh context with a short brief when supported. Pass references instead of transcripts or file dumps.
- Search before reading. Keep logs in files. Ask for up to five bullets covering changes, checks, first failure and open risks. Include paths and line numbers where useful.
- Reuse the same worker for corrections. Review only the affected changes on retry. Avoid nested delegation, redundant searches and duplicate test runs. Preserve required gates and disclose unchecked work.
