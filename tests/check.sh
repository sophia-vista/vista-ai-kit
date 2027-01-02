#!/bin/bash
# Checks skill and agent frontmatter, scans for private details, and installs into a temporary HOME.
set -euo pipefail
unset CODEX_HOME CLAUDE_CONFIG_DIR XDG_CONFIG_HOME
cd "$(dirname "$0")/.."
fail() { echo "FAIL: $*"; exit 1; }

python3 -I - <<'PY'
import re, sys
from pathlib import Path
allowed = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
bad = []
for f in list(Path("skills").glob("*/SKILL.md")) + list(Path("agents").glob("*.md")):
    m = re.match(r"---\n(.*?)\n---\n", f.read_text(), re.S)
    if not m:
        bad.append(f"{f}: no frontmatter"); continue
    fields = dict(line.split(":", 1) for line in m[1].splitlines())
    name = f.parent.name if f.name == "SKILL.md" else f.stem
    if fields.get("name", "").strip() != name:
        bad.append(f"{f}: name does not match {name}")
    for key, value in fields.items():
        v = value.strip()
        if v[:1] not in ("'", '"') and ": " in v:
            bad.append(f"{f}: unquoted ': ' in {key} is invalid YAML")
    if not fields.get("description", "").strip():
        bad.append(f"{f}: no description")
    if f.name == "SKILL.md" and set(fields) - allowed:
        bad.append(f"{f}: keys claude.ai rejects: {set(fields) - allowed}")
email = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}")
secret = re.compile(r"(sk-ant-|ghp_|github_pat_|AKIA)[A-Za-z0-9_-]{8,}")
for f in Path(".").rglob("*"):
    if f.is_file() and ".git" not in f.parts:
        t = f.read_text(errors="ignore")
        if email.search(t) or secret.search(t):
            bad.append(f"{f}: looks like an email or a key")
print("\n".join(bad))
sys.exit(1 if bad else 0)
PY

tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/.claude/skills/habits"
echo "my own note" > "$tmp/.claude/CLAUDE.md"
echo mine > "$tmp/.claude/skills/habits/SKILL.md"
echo '{"theme":"dark"}' > "$tmp/.claude/settings.json"
HOME="$tmp" CLAUDE_CONFIG_DIR= bash install.sh >/dev/null
cp -r "$tmp/.claude" "$tmp/first"
HOME="$tmp" CLAUDE_CONFIG_DIR= bash install.sh >/dev/null
diff -r "$tmp/first" "$tmp/.claude" >/dev/null || fail "second install changed files"
grep -q "my own note" "$tmp/.claude/CLAUDE.md" || fail "lost existing CLAUDE.md text"
grep -q "Personal preferences" "$tmp/.claude/CLAUDE.md" || fail "preferences missing"
grep -qx mine "$tmp/.claude/skills/habits/SKILL.md" || fail "overwrote a user's skill"
grep -q '"theme": "dark"' "$tmp/.claude/settings.json" || fail "lost settings"
[ -f "$tmp/.claude/agents/scout.md" ] || fail "agents missing"

# A run that fails midway must not stop later runs from updating the kit's files.
half="$tmp/half"; mkdir -p "$half/.claude"; echo '{bad' > "$half/.claude/settings.json"
HOME="$half" CLAUDE_CONFIG_DIR= bash install.sh >/dev/null 2>&1 && fail "accepted broken settings.json"
echo '{}' > "$half/.claude/settings.json"
out="$(HOME="$half" CLAUDE_CONFIG_DIR= bash install.sh)"
case "$out" in *"kept your own"*) fail "treats its own files as the user's after a failed run" ;; esac

guard="$tmp/.claude/kit/hooks/guard-read.sh"
head -c 40000 /dev/zero > "$tmp/big.txt"
code=0; echo "{\"tool_input\":{\"file_path\":\"$tmp/big.txt\"}}" | CLAUDE_PROJECT_DIR="$tmp/none" bash "$guard" 2>/dev/null || code=$?
[ "$code" = 2 ] || fail "guard let a big file through"
echo "{\"tool_input\":{\"file_path\":\"$tmp/big.txt\",\"limit\":5}}" | CLAUDE_PROJECT_DIR="$tmp/none" bash "$guard" || fail "guard blocked a ranged read"

python3 -I - "$tmp" <<'PY'
import json, sys, tomllib
from pathlib import Path
root = Path(sys.argv[1])
codex = root / ".codex"
assert not (codex / "settings.json").exists()
assert not (codex / "vista-ai-kit/hooks").exists()
assert (codex / "vista-ai-kit/templates/project/AGENTS.md").is_file()
for agent in Path("agents").glob("*.md"):
    data = tomllib.loads((codex / "agents" / (agent.stem + ".toml")).read_text())
    assert data["name"] == agent.stem and data["description"]
    assert data["model"] == "gpt-6.2-sol"
    assert data["model_reasoning_effort"] == ("medium" if agent.stem == "builder" else "low")
    assert data["developer_instructions"] == agent.read_text().split("---\n", 2)[2].strip()
    assert (data.get("sandbox_mode") == "read-only") == (agent.stem == "scout")
for role, effort in [("planner", "medium"), ("reviewer", "high")]:
    data = tomllib.loads((codex / "agents" / (role + ".toml")).read_text())
    assert data["name"] == role and data["model"] == "gpt-6.3-astra"
    assert data["model_reasoning_effort"] == effort and data["sandbox_mode"] == "read-only"
    assert not (root / ".claude/agents" / (role + ".toml")).exists()
routing = Path("global/codex.md").read_text().strip()
assert routing in (codex / "AGENTS.md").read_text()
assert routing not in (root / ".claude/CLAUDE.md").read_text()
assert not (codex / "config.toml").exists()
for f in Path("skills").glob("*/SKILL.md"):
    assert (root / ".agents" / f).read_bytes() == f.read_bytes()
assert len(json.loads((codex / "vista-ai-kit/installed.json").read_text())) == len(list(Path("skills").glob("*/SKILL.md"))) + len(list(Path("agents").glob("*.md"))) + len(list(Path("codex/agents").glob("*.toml")))
PY

(
  export HOME="$tmp/codex only" CODEX_HOME="$tmp/custom codex"
  mkdir -p "$HOME/.agents/skills/habits" "$CODEX_HOME/agents"
  echo mine > "$HOME/.agents/skills/habits/SKILL.md"
  echo mine > "$CODEX_HOME/agents/gate.toml"
  echo 'model = "mine"' > "$CODEX_HOME/config.toml"
  printf 'before\n<!-- vista-ai-kit:start -->\nold\n<!-- vista-ai-kit:end -->\nafter\n' > "$CODEX_HOME/AGENTS.md"
  bash install.sh codex
  [ ! -e "$HOME/.claude" ] && [ ! -e "$HOME/.codex" ] || fail "wrong target"
  grep -qx mine "$HOME/.agents/skills/habits/SKILL.md"
  grep -qx mine "$CODEX_HOME/agents/gate.toml"
  grep -qx 'model = "mine"' "$CODEX_HOME/config.toml"
  for line in before after '# Personal preferences'; do grep -Fxq "$line" "$CODEX_HOME/AGENTS.md"; done
  cp -r "$CODEX_HOME" "$tmp/snapshot"
  echo stale > "$CODEX_HOME/agents/builder.toml"
  bash install.sh codex
  diff -r "$tmp/snapshot" "$CODEX_HOME"
  echo '<!-- vista-ai-kit:end -->' >> "$CODEX_HOME/AGENTS.md"
  if bash install.sh codex >/dev/null 2>&1; then fail "accepted unmatched markers"; fi
)
HOME="$tmp/claude-only" bash install.sh claude
[ ! -e "$tmp/claude-only/.codex" ] || fail "Claude-only install wrote Codex files"
(
  export HOME="$tmp/open home" XDG_CONFIG_HOME="$tmp/config"
  dest="$XDG_CONFIG_HOME/opencode"
  mkdir -p "$dest"
  echo '{"plugins":["mine"],"agents":{"plan":{"model":"mine"}}}' > "$dest/opencode.json"
  bash install.sh opencode
  [ ! -e "$HOME/.claude" ] && [ ! -e "$HOME/.codex" ] || fail "wrong OpenCode target"
  cp -r "$dest" "$tmp/open-first"
  bash install.sh all
  diff -r "$tmp/open-first" "$dest"
  python3 -I tests/check_gradle_queue.py "$dest/gradle.ps1"
  [ -f "$HOME/.claude/CLAUDE.md" ] && [ -f "$HOME/.codex/AGENTS.md" ] || fail "all skipped a client"
  python3 -I - "$dest" "$HOME" <<'PY'
import json, sys
from pathlib import Path
dest = Path(sys.argv[1])
assert (dest / "plugins/worktree-titles.js").read_bytes() == Path("opencode/worktree-titles.js").read_bytes()
for rel in ("gradle.ps1", "gradle-status.ps1", "plugins/gradle-queue.js", "commands/builds.md"):
    target = dest / rel
    if sys.platform == "win32":
        assert target.read_bytes() == (Path("opencode") / target.name).read_bytes()
    else:
        assert not target.exists()
config = json.loads((dest / "opencode.json").read_text())
assert config["plugins"] == ["mine"] and config["agents"]["plan"]["model"] == "mine"
assert config["model"] == "openai/gpt-6.3-astra-fast"
assert config["agents"]["explore"]["model"].endswith("-free#low")
assert config["agents"]["explore"]["permissions"][0]["action"] == "codegraph_*"
for name in ("test-manager", "ui-ux", "docs-writer", "gate", "architect", "reviewer", "debugger"):
    text = (dest / f"agents/{name}.md").read_text()
    assert "mode: subagent" in text
    denied = "*" if name in ("architect", "reviewer") else "subagent"
    assert f'resource: "*"\n    effect: deny' in text and denied in text.split("permissions:")[1].split("\n")[1]
assert (dest / "skills/delegation/SKILL.md").is_file()
assert (dest / "AGENTS.md").read_text().count("<!-- vista-ai-kit:start -->") == 1
rules = Path("global/opencode.md").read_text().strip()
assert rules in (dest / "AGENTS.md").read_text()
for other in (".claude/CLAUDE.md", ".codex/AGENTS.md"):
    assert rules not in (Path(sys.argv[2]) / other).read_text()
PY
)
if command -v node >/dev/null; then node tests/worktree-titles.mjs; fi
python3 -m unittest discover -s tests -p 'test_vista_docs.py'
echo "All checks passed"
