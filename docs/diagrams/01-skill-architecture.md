# Diagram 01: Skill Architecture

![Skill architecture](images/01-skill-architecture.svg)

This package exposes one visible skill: `xray-xhttp-vpn-orchestrator/SKILL.md`.

The orchestrator reads the request, classifies it, and routes the task to the smallest internal worker module that owns the relevant workflow. Workers live under `group/workers/*/WORKER.md` and are not standalone runtime skills.

```mermaid
flowchart LR
  user["User request"] --> orch["xray-xhttp-vpn-orchestrator / SKILL.md"]
  orch --> reg["Worker Registry"]
  reg --> context["context auditor"]
  reg --> dns["DNS advisor / DNS API"]
  reg --> server["server builder / deploy"]
  reg --> client["client JSON factory"]
  reg --> split["split routing auditor"]
  reg --> runtime["runtime diagnostics"]
  reg --> obs["observability planner"]
  context --> evidence["evidence + decisions"]
  dns --> evidence
  server --> artifacts["server/client artifacts"]
  client --> artifacts
  split --> evidence
  runtime --> evidence
  obs --> evidence
```

Key rule: no worker output is accepted just because a file exists. The orchestrator must check evidence, stop rules, and mutation gates.
