#!/bin/bash
# Installs the kit into ~/.claude. Safe to run again: it updates its own files and
# leaves anything it did not install alone.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
exec python3 -I - "$src" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" <<'PY'
import json, shutil, sys
from pathlib import Path

src, dest = Path(sys.argv[1]), Path(sys.argv[2])
kit = dest / "kit"
manifest = kit / "installed.json"
kit.mkdir(parents=True, exist_ok=True)
old = set(json.loads(manifest.read_text())) if manifest.exists() else set()

wanted = {f"agents/{p.name}": p for p in (src / "agents").glob("*.md")}
wanted.update({f"skills/{p.name}": p for p in (src / "skills").iterdir() if p.is_dir()})

def remove(path):
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()

for rel in old - set(wanted):
    remove(dest / rel)

installed = []
for rel, source in sorted(wanted.items()):
    target = dest / rel
    if target.exists() and rel not in old:
        print(f"kept your own {rel}")
        continue
    remove(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    (shutil.copytree if source.is_dir() else shutil.copy2)(source, target)
    installed.append(rel)

for folder in ("hooks", "templates"):
    remove(kit / folder)
    shutil.copytree(src / folder, kit / folder)

# Preferences live between markers, so text you wrote yourself survives updates.
start, end = "<!-- vista-ai-kit:start -->", "<!-- vista-ai-kit:end -->"
memory = dest / "CLAUDE.md"
text = memory.read_text() if memory.exists() else ""
if start in text and end in text:
    head, _, rest = text.partition(start)
    text = head + rest.partition(end)[2]
block = f"{start}\n{(src / 'global' / 'CLAUDE.md').read_text().strip()}\n{end}\n"
memory.write_text((text.strip() + "\n\n" if text.strip() else "") + block)

# Add the hook without touching other settings.
settings = dest / "settings.json"
data = json.loads(settings.read_text()) if settings.exists() else {}
command = f"bash '{kit / 'hooks' / 'guard-read.sh'}'"
entries = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
if not any(h.get("command") == command for e in entries for h in e.get("hooks", [])):
    entries.append({"matcher": "Read", "hooks": [{"type": "command", "command": command, "timeout": 10}]})
    settings.write_text(json.dumps(data, indent=2) + "\n")

manifest.write_text(json.dumps(installed) + "\n")
print(f"vista-ai-kit installed: {len(installed)} agents and skills into {dest}")
PY
