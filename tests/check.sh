#!/bin/bash
# Checks skill and agent frontmatter, scans for private details, and installs into a temporary HOME.
set -euo pipefail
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
echo "All checks passed"
