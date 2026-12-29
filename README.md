# vista-ai-kit

Shared personal preferences, six skills and four shared agents for Claude Code and Codex. Project instructions take priority over personal preferences.

## Install

Run as the account that will use the kit. Requires Bash and Python 3.9+. From a checkout, run one of these commands.

```bash
bash install.sh codex
bash install.sh claude
bash install.sh both
```

Running without arguments installs both clients. Start a new session after installation.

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

Run `bash tests/check.sh` with Python 3.11+ to check both installers in temporary homes and parse generated TOML.
