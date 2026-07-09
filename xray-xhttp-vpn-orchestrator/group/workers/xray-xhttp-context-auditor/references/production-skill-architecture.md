# Production Skill Architecture

This group is packaged as one visible Codex skill with internal worker modules:

```text
xray-xhttp-vpn-orchestrator/
├── SKILL.md
├── group/
│   ├── references/
│   └── workers/
│       └── worker-name/
│           ├── WORKER.md
│           ├── references -> ../../references
│           ├── scripts/
│           ├── assets/
│           ├── agents/
│           └── evals/
├── references/
├── scripts/
├── assets/
├── agents/
└── evals/
```

The outer `SKILL.md` is the only runtime-visible routing layer. Internal `WORKER.md` files keep worker contracts, trigger boundaries, stop rules, and evidence requirements, but they are not installed as independent Codex skills. Long domain rules live in `group/references/`; deterministic helpers live in `scripts/`; templates live in `assets/`; specialized prompts live in `agents/`.

## Required Gates

- Inputs, outputs, trigger conditions, non-goals.
- Tool and dependency reality.
- Permission and secret boundaries.
- Failure modes and retry policy.
- Evidence rule.
- Eval or review path.
- Packaging/reporting path.
- Final review before production-ready claims.

## Group Rule

The orchestrator coordinates workers but does not silently accept worker output. Completion requires artifact existence, evidence, review, and acceptance.
