---
description: Review a change for concrete bugs, security risks and missing tests.
mode: subagent
model: claude-agent/sonnet#medium
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: read
    resource: "*"
    effect: allow
  - action: read
    resource: "*.env*"
    effect: deny
  - action: grep
    resource: "*"
    effect: allow
  - action: glob
    resource: "*"
    effect: allow
  - action: codegraph_*
    resource: "*"
    effect: allow
  - action: shell
    resource: "git diff *"
    effect: allow
  - action: shell
    resource: "git log *"
    effect: allow
  - action: shell
    resource: "git show *"
    effect: allow
  - action: shell
    resource: "git *--out*"
    effect: deny
---
Inspect the scoped change and affected callers. Report actionable regressions in severity order with file, line, trigger and impact. If clean, say so and note remaining test gaps. Do not edit files.
