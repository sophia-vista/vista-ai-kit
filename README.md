# vista-ai-kit

Shared personal preferences, skills and agents for Claude Code, Codex and OpenCode V2. Project instructions take priority over personal preferences.

## Project documentation

Ask your agent to use `vista-docs` to index project Markdown and write or refresh readable documentation. It searches locally by heading and section, resolves file and symbol references (explicit and inferred), shows ambiguity with source candidates, supports doc-section-to-code and code-to-doc navigation, and preserves a review baseline across re-indexing. When available, CodeGraph supplies graph relationships, callers/callees, and related changed files through its public CLI; the agent checks source and writes prose using its normal model allowance. The index offers local lexical search with no API key and no paid API, does not add nodes to CodeGraph's database, and requires an explicit incremental `index` or `refresh` command; it does not watch files or guarantee exhaustive impact analysis. It skips Git-ignored files, including tracked ones. Use `stale` to see changed references and CodeGraph/Git candidates, then `acknowledge` only after review. Templates for module overviews, feature guides, architecture, and end-to-end flows live in `skills/vista-docs/templates/`. Keep the generated `.vista-docs/` cache out of version control; it ignores itself with `.vista-docs/.gitignore`. Lexical search misses paraphrased concepts; the schema leaves room for a later semantic or hybrid index without changing the workflow.

Example: “Use vista-docs to document the current expedition reward flow and compare it with our existing design notes. Cite the source and mark uncertainty.”

## Install

Run as the account that will use the kit. Requires Bash and Python 3.9+. From a checkout, run one of these commands.

```bash
bash install.sh codex
bash install.sh claude
bash install.sh both
bash install.sh opencode
bash install.sh all
```

Running without arguments or with `both` installs Claude Code and Codex. `all` includes OpenCode. Start a new session after installation.

## Cloud setup

When the kit is already checked out, use `bash /workspace/vista-ai-kit/install.sh codex` in the environment setup script. Otherwise use the following script with Git and repository access. Change the last argument to `claude` or `both` as needed.

```bash
#!/bin/bash
set -euo pipefail
kit="$HOME/vista-ai-kit"
if [ -d "$kit/.git" ]; then
  git -C "$kit" pull --ff-only
else
  git clone --depth 1 https://github.com/sophia-vista/vista-ai-kit "$kit"
fi
bash "$kit/install.sh" codex
```

This follows the default branch. It installs personal tools only. Run project dependency setup separately.

## Installed files

| Component | Claude Code | Codex |
| --- | --- | --- |
| Preferences from `global/CLAUDE.md` | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` |
| Skills | `~/.claude/skills/` | `~/.agents/skills/` |
| Agents | `~/.claude/agents/*.md` | `~/.codex/agents/*.toml` |
| Templates and ownership manifest | `~/.claude/kit/` | `~/.codex/vista-ai-kit/` |
| Large file guard | PreToolUse hook in settings.json | Read ranges by instruction only |

`CLAUDE_CONFIG_DIR` and `CODEX_HOME` override the corresponding client directories. Codex skills always use the user's home directory. Codex adds two read-only roles for planning and review. Scout is also read-only. Claude model aliases and tool lists stay in Claude.

## OpenCode routing

The OpenCode plugin prefixes top-level session titles with the linked Git worktree folder, for example `[feature-a] Fix navigation`. It checks on model and tool activity. A shell tool's explicit working directory can identify a linked checkout even when the session was opened in the main checkout. Use the shell `workdir` field when working in a different checkout. Switching worktrees updates the prefix while keeping the original title.

From a phone connected to the same Windows OpenCode server, send `/builds` for a snapshot. This uses the server's PowerShell and submits the status, including worktree folder names, to the current chat model. No extra listener is needed. A busy queue without a status file shows an estimated worktree if exactly one Gradle wrapper process is visible. Older wrappers can hold the lock without reporting waiting builds or results.

Open a small live build monitor from PowerShell (adjust the path for a custom config location):

```powershell
Start-Process powershell -ArgumentList "-NoProfile -File `"$HOME\.config\opencode\gradle-status.ps1`""
```

Press `Q` to quit. For a snapshot run `& "$HOME/.config/opencode/gradle-status.ps1" -Once`. Only builds started through the updated wrapper report status. The monitor stores worktree folder names and results locally, without command arguments or logs.

On Windows the OpenCode install includes `plugins/gradle-queue.js` and `gradle.ps1`. Start a PowerShell command with `./gradlew` or `.\gradlew.bat` from the project root. One build runs at a time across OpenCode worktrees in the same Windows session, with two workers, parallel project execution disabled, build caching enabled and a ten-minute Gradle daemon idle timeout. Other shells, IDE builds and commands inside scripts run independently. If PowerShell blocks local scripts, check your device's execution policy. The installer leaves existing personal files alone.

On Windows you can also run `python -X utf8 install.py opencode`. The installer uses `~/.config/opencode` (or `$XDG_CONFIG_HOME/opencode`) for `AGENTS.md`, skills, Markdown agents and the `vista-ai-kit` manifest and templates. Built-in Build and Explore cover builder and scout. The kit reuses the shared gate and docs-writer.

The installer adds missing top-level settings and missing agent entries to `opencode.json`. Existing entries, including plugins, win on every install, so apply later changes to the defaults yourself. If you use `opencode.jsonc`, merge [the defaults](opencode/defaults.json) yourself. Use `opencode debug agents` to check the result.

| Role | Default | Manual alternative |
| --- | --- | --- |
| Build, test-manager | Astra Fast medium | Sonnet medium |
| Plan, reviewer, ui-ux | Sonnet medium | Astra medium |
| Architect | Opus high | Astra high |
| Debugger | Astra high | Opus high |
| Explore, general, docs-writer, gate, title, summary | DeepSeek V4.1 Flash Free low | Astra Fast low |

`claude-agent/sonnet` and `claude-agent/opus` are rolling aliases (5.6 at setup). Check availability with `/models`. A session selection persists across primary agent changes. Select Sonnet manually if switching to Plan in an existing Astra session.

Use specialists on demand, for example “Ask ui-ux to check the mobile checkout” or “Ask test-manager to reproduce the failing test.” Tool output is capped at 600 lines or 32 KiB per result. Narrow the query or inspect the saved log for missing details.

Free availability can change. Title and summary tasks can send conversation content to OpenCode's free provider automatically. For private work, remove or replace the free model entries before starting a session. For manual fallback, select an alternative with `/models` and continue directly. For pinned subagents or background roles, change `agents.<name>.model` in the config. No automatic retry across providers or paid DeepSeek API is configured.

Kit subagents cannot launch other subagents. `global/opencode.md` adds session rules for OpenCode only, including deleting a worktree after its PR is merged. This is an instruction the agent follows during a session, not a background job.

## Codex routing

For the fewest handoffs on feature work, start with Astra. For routine work, start with Sol. The installer leaves your main model and config.toml alone.

| Role | Model | Effort |
| --- | --- | --- |
| Planner | GPT-6.3 Astra | Medium |
| Reviewer | GPT-6.3 Astra | High |
| Builder | GPT-6.2 Sol | Medium |
| Scout, gate, docs-writer | GPT-6.2 Sol | Low |

The delegation skill guides role selection when the client supports custom agents and delegation is authorized. A session already using Astra can plan and review directly. The limits are guidance, not enforced token quotas. If a model is unavailable, keep the task in the current session.

## Updating

Rerun the installer after updating the checkout. Existing personal skills and agents are skipped on first install. The kit replaces files it previously installed, including edits inside managed skill folders. Keep personal notes outside the marked preference block. Removing the cloud setup command stops future installs. Existing files remain until removed or the environment is rebuilt.

Run `bash tests/check.sh` with Python 3.11+ to check all three clients in temporary homes and parse generated TOML.
