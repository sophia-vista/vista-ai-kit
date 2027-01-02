import argparse
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

src = Path(__file__).resolve().parent
home = Path.home()
start, end = "<!-- vista-ai-kit:start -->", "<!-- vista-ai-kit:end -->"


def preferences(memory, client):
    text = memory.read_text() if memory.exists() else ""
    rules = (src / "global/CLAUDE.md").read_text().strip()
    if client != "claude":
        rules += "\n\n" + (src / f"global/{client}.md").read_text().strip()
    block = f"{start}\n{rules}\n{end}"
    if start not in text and end not in text:
        return text + ("\n\n" if text else "") + block + "\n"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValueError(f"Check kit markers in {memory}")
    return text.partition(start)[0] + block + text.partition(end)[2]


def agent_text(path):
    _, header, body = path.read_text().split("---\n", 2)
    description = next(line.removeprefix("description: ") for line in header.splitlines()
                       if line.startswith("description: "))
    return description, body.strip()


def codex_agent(path):
    description, body = agent_text(path)
    fields = dict(name=path.stem, description=description, developer_instructions=body)
    fields["model"] = "gpt-6.2-sol"
    fields["model_reasoning_effort"] = "medium" if path.stem == "builder" else "low"
    if path.stem == "scout":
        fields["sandbox_mode"] = "read-only"
    return "".join(f"{key} = {json.dumps(value, ensure_ascii=False)}\n"
                   for key, value in fields.items())


def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def opencode_settings(dest):
    path = dest / "opencode.json"
    if (dest / "opencode.jsonc").exists():
        print("Kept opencode.jsonc. Merge opencode/defaults.json manually for model and output defaults.")
        return
    if path.is_symlink():
        raise ValueError(f"Refusing to replace symlink {path}")
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    defaults = json.loads((src / "opencode/defaults.json").read_text())
    for name, agent in defaults.pop("agents").items():
        data.setdefault("agents", {}).setdefault(name, agent)
    for key, value in defaults.items():
        data.setdefault(key, value)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as staging:
        tmp = Path(staging) / path.name
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp.chmod(0o600)
        os.replace(tmp, path)


def install(client):
    claude = client == "claude"
    opencode = client == "opencode"
    if opencode:
        dest = Path(os.getenv("XDG_CONFIG_HOME") or home / ".config") / "opencode"
    else:
        dest = Path(os.getenv("CLAUDE_CONFIG_DIR" if claude else "CODEX_HOME") or home / ("." + client))
    skills = home / ".agents/skills" if client == "codex" else dest / "skills"
    kit = dest / "kit" if claude else dest / "vista-ai-kit"
    manifest = kit / "installed.json"
    memory = dest / ("CLAUDE.md" if claude else "AGENTS.md")
    updated = preferences(memory, client)
    if claude:
        settings = dest / "settings.json"
        data = json.loads(settings.read_text()) if settings.exists() else {}
        command = "bash '" + str(kit / "hooks/guard-read.sh").replace("'", "'\"'\"'") + "'"
        entries = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
        if not any(h.get("command") == command for e in entries for h in e.get("hooks", [])):
            entries.append({"matcher": "Read", "hooks": [{"type": "command", "command": command, "timeout": 10}]})

    roots = {"agents": dest / "agents", "skills": skills}
    wanted = {"skills/" + p.parent.name: p.parent for p in (src / "skills").glob("*/SKILL.md")}
    for path in (src / "agents").glob("*.md"):
        if claude:
            wanted["agents/" + path.name] = path
        elif opencode:
            if path.stem in ("docs-writer", "gate"):
                description, body = agent_text(path)
                wanted["agents/" + path.name] = (
                    f"---\ndescription: {json.dumps(description)}\nmode: subagent\n"
                    f'permissions:\n  - action: subagent\n    resource: "*"\n    effect: deny\n---\n{body}\n')
        else:
            wanted["agents/" + path.stem + ".toml"] = codex_agent(path)

    queue = {}
    if opencode:
        for path in (src / "opencode/agents").glob("*.md"):
            wanted["agents/" + path.name] = path
        roots.update(config=dest, plugins=dest / "plugins", commands=dest / "commands")
        wanted["plugins/worktree-titles.js"] = src / "opencode/worktree-titles.js"
        queue = {"config/gradle.ps1": src / "opencode/gradle.ps1",
                 "config/gradle-status.ps1": src / "opencode/gradle-status.ps1",
                 "plugins/gradle-queue.js": src / "opencode/gradle-queue.js"}
        if os.name == "nt":
            wanted.update(queue)
            wanted["commands/builds.md"] = src / "opencode/builds.md"
    if client == "codex":
        for path in (src / "codex/agents").glob("*.toml"):
            wanted["agents/" + path.name] = path

    old = set(json.loads(manifest.read_text())) if manifest.exists() else set()
    targets = {}
    for rel in old | wanted.keys():
        client_file = rel in queue or (opencode and rel in {"commands/builds.md", "plugins/worktree-titles.js"})
        if not client_file and not re.fullmatch(r"(skills/[\w-]+|agents/[\w-]+\.(md|toml))", rel):
            raise ValueError(f"Invalid kit path {rel}")
        folder, name = rel.split("/")
        targets[rel] = roots[folder] / name

    installed = []
    for rel in sorted(wanted):
        target = targets[rel]
        if target.is_symlink() or (target.exists() and rel not in old):
            print(f"kept your own {target}")
        else:
            installed.append(rel)

    if opencode:
        if queue.keys() - set(installed):
            installed = [rel for rel in installed if rel not in queue]
        opencode_settings(dest)
    kit.mkdir(parents=True, exist_ok=True)
    for rel in old - wanted.keys():
        if not targets[rel].is_symlink():
            remove(targets[rel])
    manifest.write_text(json.dumps(installed) + "\n")
    for rel in installed:
        source, target = wanted[rel], targets[rel]
        target.parent.mkdir(parents=True, exist_ok=True)
        remove(target)
        if isinstance(source, str):
            target.write_text(source)
        elif source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)

    for folder in (("hooks", "templates") if claude else ("templates",)):
        remove(kit / folder)
        shutil.copytree(src / folder, kit / folder)
    memory.write_text(updated)
    if claude:
        settings.write_text(json.dumps(data, indent=2) + "\n")
    print(f"vista-ai-kit installed for {client}: {len(installed)} items, preferences in {memory}")


parser = argparse.ArgumentParser()
parser.add_argument("client", nargs="?", choices=["claude", "codex", "opencode", "both", "all"], default="both")
choice = parser.parse_args().client
groups = {"both": ("claude", "codex"), "all": ("opencode", "claude", "codex")}
for client in groups.get(choice, (choice,)):
    install(client)
