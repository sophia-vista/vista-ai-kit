#!/bin/bash
# Blocks reading a whole file over 32 KB, which would stay in context for the rest of the session.
# Stands aside when the project has its own guard.
[ -e "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/guard-read.sh" ] && exit 0
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 -I -c '
import json, os, sys
LIMIT = 32 * 1024
SKIP = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".ipynb")
try:
    ti = json.load(sys.stdin).get("tool_input") or {}
    p = ti.get("file_path") or ""
    if not p or any(ti.get(k) for k in ("offset", "limit", "pages", "allow_large")):
        sys.exit(0)
    if p.lower().endswith(SKIP) or os.path.basename(p) in ("CLAUDE.md", "SKILL.md") or not os.path.isfile(p):
        sys.exit(0)
    size = os.path.getsize(p)
except Exception:
    sys.exit(0)
if size > LIMIT:
    sys.stderr.write("Blocked: %s is %d KB. Grep for what you need, then Read a range with offset and limit.\n" % (p, size // 1024))
    sys.exit(2)
'
