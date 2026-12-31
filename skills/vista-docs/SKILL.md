---
name: vista-docs
description: Index project Markdown, connect documentation to source, and create or update evidence-backed human-readable project documentation using CodeGraph when available. Use when asked to map, generate, check, or refresh project documentation.
---

# Project documentation

Use the accompanying `index.py` as a local, deterministic Markdown index. Find it beside this skill. Run `python3 <skill-directory>/index.py --help` for the commands. It uses only Python's standard library and does not call a model. Indexing creates `.vista-docs/index.sqlite3` in the project; treat that directory as local cache and avoid committing it.

1. Read project instructions and identify the user's requested scope. Preserve existing documentation conventions and human-authored material. Do not overwrite existing files without inspecting them.
2. Run `python3 <skill-directory>/index.py index <project-root>` to index Git-visible Markdown sections and explicit existing file paths. Git and a Git repository are required. It does not index ignored files even if they are tracked. Do not index sensitive or personal content without authorization.
3. Search with `python3 <skill-directory>/index.py search <project-root> <query>`. Results include paths and line numbers. Search is lexical, not semantic. Inspect the cited section and source before relying on it. Explicit path matches are evidence of a mention, not proof of behavior. Symbol links are not inferred by the index.
4. Use available CodeGraph MCP tools or CLI to find related code, callers and paths; verify claims in source. If unavailable or stale, say so and use project search. Never claim complete coverage from a static graph. Follow dynamic calls, registrations and configuration where relevant.
5. Create or selectively update readable Markdown in the project's existing documentation location, or `docs/` if none exists. Explain purpose, current behavior and relevant flows in plain language. Include source paths and line numbers where practical. Distinguish implemented behavior, documented intent, uncertainty and disagreements; do not invent facts. Retain useful existing content and make gaps explicit.
6. Run `python3 <skill-directory>/index.py stale <project-root>` to list indexed sections whose explicitly referenced files have changed or disappeared. This is a candidate list, not an exhaustive impact analysis; also use Git changes and CodeGraph to find other affected docs. After reviewing and updating all flagged sections, run `acknowledge <project-root>` to establish a new baseline. Re-indexing alone preserves the previous baseline.

Explain that document generation uses the active agent's model and allowance. The local index does not generate prose, provide semantic search, modify CodeGraph's own database, or automatically watch files. Report what was updated, evidence checked and unresolved gaps.
