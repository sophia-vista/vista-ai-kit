---
name: vista-docs
description: Index project Markdown, connect documentation to source and symbols, and create or update evidence-backed human-readable project documentation using CodeGraph when available. Use when asked to map, generate, check, or refresh project documentation.
---

# Project documentation

Use the accompanying `index.py` as a local, deterministic Markdown index and CodeGraph companion. Find it beside this skill. Run `python3 <skill-directory>/index.py --help` for commands. It uses only Python's standard library, calls no model itself, and keeps its cache in `.vista-docs/index.sqlite3` with `.vista-docs/.gitignore`; do not commit that cache. Git and a Git repository are required. Ignored files are skipped even if tracked.

Templates live in `templates/` beside `index.py`: `module-overview.md`, `feature-guide.md`, `architecture.md`, and `flow.md`. Use them as structures for new or refreshed documents. Preserve existing human-written prose, project conventions, and useful prior content instead of overwriting it.

## Index and navigate

- Run `index <project-root>` to build or incrementally refresh the index. It records Markdown documents, headings and sections, explicit file paths and backtick symbol references, inferred symbol mentions, and both directions of navigation. Documents are parsed by heading; fenced code blocks are not treated as headings.
- Use `index <project-root> --full` to reparse every document, `--no-codegraph` to skip CodeGraph checks, or `refresh` as an alias for incremental `index`. Re-indexing preserves existing reference baselines, so source changes stay flagged until acknowledged. There is no file watcher; run `index` again after editing docs or code.
- Search with `search <project-root> <query>`. Results show paths, lines, headings, and snippets. Search is local, deterministic, lexical word matching and needs no API key. It is not semantic search: paraphrases or concepts without shared words will be missed. The schema is intentionally simple so a later embedding or hybrid index can be added without changing the documented commands.
- Inspect a section and its linked code with `section <project-root> <doc-path> [line]`. List document sections that reference a file or symbol with `backlinks <project-root> <path-or-symbol>`. Show raw section content plus referenced source lines with `evidence <project-root> <doc-path> [line]` before writing claims.
- Reference links are labelled `explicit` (path, Markdown link, or backtick symbol/symbol-like mention found statically) or `inferred` (CamelCase or call-like prose mentions). Ambiguous symbols list candidate paths and line numbers for review; unresolved or missing refs are never hidden. Static scanning cannot catch every dynamic call, registration, generated file, or implicit dependency.

## CodeGraph

CodeGraph is optional but useful for graph relationships, callers/callees, and content queries. The index calls its public CLI only, usually found on `PATH` or via `CODEGRAPH_BIN`; on Windows it can also find the per-user installed command. It never edits CodeGraph's own database. Run `index` to see status, run `codegraph <project-root> <query>` for graph-assisted exploration, and run `codegraph init` or `codegraph sync` yourself if you choose to create or refresh the graph. The index prints clearly whether CodeGraph is ready, stale, uninitialized, disabled, or unavailable; stale graph output is a navigation hint, not proof. When CodeGraph is unavailable or missing, the index falls back to its local symbol scan, and `codegraph` prints local symbol matches plus a limit warning. CodeGraph query calls during indexing are batched through a local cache and capped per run; rerun `index` to continue after a cap message.

## Documentation workflow

1. Read project instructions and scope the request. Check existing docs before changing them.
2. Run `index <project-root>` and inspect relevant sections with `search`, `section`, `evidence`, `backlinks`, and `codegraph`. Verify claims in current source and tests.
3. Choose a template and write or selectively update readable Markdown in the project's existing documentation location, or `docs/` if none exists. Explain purpose, current behavior, and flows in plain language. Cite `path:line` for evidence. Clearly separate current behavior, planned or documented intent, disagreements between docs and code, unresolved questions, and static-analysis limits. Do not present inferred links, stale CodeGraph output, or guesses as fact.
4. Run `stale <project-root>` to list indexed references whose files changed or disappeared, changed documents, and any Git or CodeGraph related sections that may need review. `stale` candidates include sections linked through CodeGraph callers/callees and changed files; treat them as uncertainty, not proof. Also review Git changes directly.
5. After reviewing and updating flagged sections, run `acknowledge <project-root>` to explicitly accept the current baseline. Never acknowledge unreviewed changes. Re-running `index` alone does not clear the baseline.

Document generation uses the active agent's model and allowance. The local index does not generate prose, call a paid API, provide semantic search, watch files, or guarantee exhaustive impact analysis. Report what changed, what evidence was checked, and what remains uncertain or unverified.
