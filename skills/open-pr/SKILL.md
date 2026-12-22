---
name: open-pr
description: Branch, check and open a pull request. Use when work is ready to ship or the user asks for a PR, in a project that has no shipping rules of its own.
---

# Opening a pull request

The project's own shipping rules win over this.

1. Work on a branch from the latest default branch, or on the branch the session assigns. One topic per branch, and never reuse a branch whose PR is merged or closed.
2. Commit in small steps with messages that say what changed.
3. Before opening: merge in the latest default branch, run the project's tests and build, and read the whole diff once.
4. Open the PR using the repository's template if it has one. Title: `<type>(<area>): <what changed>`. In the body: what and why, how it was checked, what you assumed, and what could not be checked.
5. If the repository has CI, wait for the result. Fix failures your change caused, without skipping or loosening tests, and report any it didn't cause. Then stop: the owner merges unless the project says otherwise.
6. Reply with the PR link first, then anything that needs a decision.
