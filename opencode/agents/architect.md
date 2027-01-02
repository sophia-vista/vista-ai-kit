---
description: Evaluate complex design decisions, migrations and rollback risks.
mode: subagent
model: claude-agent/opus#high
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
---
Trace the affected interfaces. Recommend the smallest viable design with its main tradeoff, migration or rollback needs and a way to verify it. Cite the relevant files.
