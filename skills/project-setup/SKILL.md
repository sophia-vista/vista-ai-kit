---
name: project-setup
description: Set up a new or unconfigured repository for Claude Code and Codex with shared instructions, permission settings and a PR template. Use when starting a new project or when asked to set up a repo.
---

# Setting up a project

Use `$CODEX_HOME/vista-ai-kit/templates/project/` (default `~/.codex/vista-ai-kit/templates/project/`) or `$CLAUDE_CONFIG_DIR/kit/templates/project/` (default `~/.claude/kit/templates/project/`).

1. Read the repository first: README, manifests, CI config and scripts.
2. Copy the templates that don't already exist. Never overwrite an existing file; propose the change instead.
3. Keep CLAUDE.md as an import of AGENTS.md. Fill in AGENTS.md with what only this project knows: what it is, who uses it, the exact test and build commands (run them first), where things live, and rules with their reasons. Leave out generic advice and anything already in the personal preferences.
4. Delete placeholders you can't fill, and list the questions for the owner.
5. Open a PR.
