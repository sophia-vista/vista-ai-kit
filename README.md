# vista-ai-kit

My setup for Claude Code: preferences, subagents, skills and a hook, the same in every cloud session.

## Install from your phone

1. In the Claude app or claude.ai/code, open your cloud environment's settings.
2. Paste this into **Setup script** and save:

   ```bash
   git clone --depth 1 https://github.com/sophia-vista/vista-ai-kit /opt/vista-ai-kit \
     && bash /opt/vista-ai-kit/install.sh || echo "vista-ai-kit not installed"
   ```

3. Start a new session and ask: "what kit is loaded?"

This needs the repository to be public.

## Update and remove

- **Update:** merge your change to `main`. New sessions get it when the environment cache rebuilds (about two days), or sooner if you edit the setup script.
- **Remove:** delete the lines from the setup script.

## What's inside

| Folder | Holds |
| :- | :- |
| `global/` | Preferences for every session |
| `agents/` | scout, gate, builder, docs-writer |
| `skills/` | habits, delegation, open-pr, cut-release, retro, project-setup |
| `hooks/` | Guard against reading huge files whole |
| `templates/` | Starter files for a new repository |

A project's own instructions win over the preferences here.
