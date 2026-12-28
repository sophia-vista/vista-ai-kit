# vista-ai-kit

Personal instructions, agents, skills and hooks for Claude Code and Codex, installed by `install.sh`. The repo is public: no names, emails, secrets or details of private projects.

- Test: `bash tests/check.sh`, before every commit.
- `global/CLAUDE.md` loads in every session, so every line there has to earn its cost.
- Personal skills override project skills with the same name, so don't name a skill something a project is likely to use (`ship-pr`, `release`, `reflect`).
- Write for current Claude and OpenAI models: plain sentences with the reason, goals and checks rather than long step lists, no all-caps pressure. Keep rules narrow, since they are followed literally.
- Skill frontmatter stays within `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`, so it can be uploaded to claude.ai.
- Claude agents use model aliases (`haiku`, `sonnet`), not dated IDs.
- Changes go through a pull request to `main`; the owner merges.
