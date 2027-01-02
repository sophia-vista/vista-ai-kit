import { fileURLToPath } from "node:url";

export default {
  id: "gradle-queue",
  async setup(ctx) {
    if (process.platform !== "win32") return;
    const script = fileURLToPath(new URL("../gradle.ps1", import.meta.url)).replaceAll("'", "''");
    await ctx.tool.hook("execute.before", (event) => {
      if (event.tool !== "shell" || typeof event.input?.command !== "string") return;
      const command = event.input.command.replace(
        /^\s*(?:&\s*)?(?:\.[\\/])?gradlew(?:\.bat)?(?=\s|$)/i,
        () => `& '${script}'`,
      );
      if (command !== event.input.command) event.input = { ...event.input, command };
    });
  },
};
