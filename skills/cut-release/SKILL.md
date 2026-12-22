---
name: cut-release
description: Gather what merged since the last release tag into one release PR with a version bump and changelog entry. Use when asked to release, cut a version or write release notes. Add "dry run" to only report. A project's own release command or skill comes first.
---

# Cutting a release

A dry run changes nothing: do steps 1 to 3 and report.

1. Find the last `vX.Y.Z` tag and list what merged after it. If nothing did, say so and stop.
2. Pick the bump from the highest change: breaking, feature, or fix. Below 1.0, breaking and feature bump the minor and a fix bumps the patch. Chores and docs alone need no release. Going to 1.0 is the owner's call.
3. Draft a changelog entry in the file's existing style: one line on what the release is about, then one plain-words bullet per change a user would notice, each with its PR number. Link only screenshots that exist.
4. Set the version where the project keeps it, add the entry and run the project's full test and build. If anything fails, stop and report it.
5. Open a PR titled `chore(repo): Release X.Y.Z` and stop. Tagging and merging are the owner's, unless the project's release rules say otherwise.
