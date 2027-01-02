import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const source = readFileSync(new URL("../opencode/worktree-titles.js", import.meta.url));
const { default: plugin } = await import(`data:text/javascript;base64,${source.toString("base64")}`);

const root = mkdtempSync(join(tmpdir(), "title-test-"));
const main = join(root, "main");
const stored = new Map();
const session = { title: "[UI] Fix layout" };
async function open(directory) {
  const hooks = {};
  const hook = (name, fn) => { hooks[name] = fn; };
  await plugin.setup({
    location: { directory },
    storage: { get: k => stored.get(k), set: (k, v) => stored.set(k, v), remove: k => stored.delete(k) },
    session: { hook, get: () => session, update: ({ title }) => { session.title = title; } },
    tool: { hook },
  });
  await hooks.context({ sessionID: "test" });
  return workdir => hooks["execute.before"]({ sessionID: "test", tool: "shell", input: { workdir } });
}
try {
  mkdirSync(join(main, ".git"), { recursive: true });
  for (const name of ["one", "two"]) {
    mkdirSync(join(root, name, "src"), { recursive: true });
    writeFileSync(join(root, name, ".git"), `gitdir: ../main/.git/worktrees/${name}\n`);
  }
  const shell = await open(main);
  assert.equal(session.title, "[UI] Fix layout");
  await shell(join(root, "one", "src"));
  await shell(join(root, "one"));
  assert.equal(session.title, "[one] [UI] Fix layout");
  await shell(join(root, "two"));
  assert.equal(session.title, "[two] [UI] Fix layout");
  await open(join(root, "one"));
  assert.equal(session.title, "[one] [UI] Fix layout");
  await open(main);
  assert.equal(session.title, "[UI] Fix layout");
  session.parentID = "parent";
  await open(join(root, "two"));
  assert.equal(session.title, "[UI] Fix layout");
} finally {
  rmSync(root, { recursive: true, force: true });
}
