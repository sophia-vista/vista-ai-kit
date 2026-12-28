---
name: delegation
description: Token-aware delegation. Use before spawning a subagent, before a long build or test run, or when a session is getting long or expensive. A project's own delegation skill comes first.
---

# Delegation and usage

Every request resends the whole context, so big files and noisy output cost on every later turn.

- When authorized, delegate if it keeps something large out of the main chat: a broad search (`scout`), a long build or test (`gate`), a well-specified edit (`builder`), records (`docs-writer`). A task that takes a few tool calls you do yourself, since a cold subagent has to reread what you already know.
- Give each subagent a self-contained prompt: files, goal and what to return. Run independent ones in parallel and ask for short reports.
- Check what a subagent reports before passing it on as done.
- Design decisions and the final review stay in the main session.
- Trim command output to failures and totals. Open images only for what you changed.
