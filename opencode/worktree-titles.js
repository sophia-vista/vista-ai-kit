import { existsSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";

function checkout(directory) {
  let root = resolve(directory);
  while (root !== dirname(root)) {
    const git = join(root, ".git");
    if (existsSync(git)) {
      if (statSync(git).isDirectory()) return { root, git };
      const pointer = readFileSync(git, "utf8").trim();
      if (!pointer.startsWith("gitdir: ")) return;
      const admin = resolve(root, pointer.slice(8));
      if (basename(dirname(admin)) !== "worktrees") return;
      return { root, git: dirname(dirname(admin)), name: basename(root) };
    }
    root = dirname(root);
  }
}

export default {
  id: "worktree-titles",
  async setup(ctx) {
    let home;
    try { home = checkout(ctx.location.directory); } catch { return; }
    if (!home) return;
    const seen = new Map();
    async function sync({ sessionID, tool, input }) {
      if (!sessionID) return;
      try {
        const workdir = tool === "shell" && input?.workdir;
        if (seen.has(sessionID) && !workdir) return;
        const target = workdir ? checkout(resolve(ctx.location.directory, workdir)) : home;
        if (!target || target.git !== home.git) return;
        if (seen.has(sessionID) && (!target.name || seen.get(sessionID) === target.name)) return;
        const key = `worktree/${sessionID}`;
        const saved = await ctx.storage.get(key);
        const name = target.name ?? (saved?.home === home.root ? saved.name : undefined);
        if (!name && !saved) {
          seen.set(sessionID, "");
          return;
        }
        const session = await ctx.session.get({ sessionID });
        if (!session.title || session.parentID || /^New session(?: - |$)/.test(session.title)) return;
        const old = `[${saved?.name}] `;
        const base = saved && session.title.startsWith(old) ? session.title.slice(old.length) : session.title;
        const prefix = name ? `[${name}] ` : "";
        const title = base.startsWith(prefix) ? base : prefix + base;
        if (title !== session.title) await ctx.session.update({ sessionID, title });
        if (name) await ctx.storage.set(key, { name, home: home.root });
        else await ctx.storage.remove(key);
        seen.set(sessionID, name || "");
      } catch {}
    }
    await ctx.session.hook("context", sync);
    await ctx.tool.hook("execute.before", sync);
  },
};
