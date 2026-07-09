---
name: runtime-diagnostics
description: Diagnose Xray/VLESS/XHTTP runtime symptoms such as traffic stalls, DNS leaks, socket missing, upstream timeout, default-route takeover, and JSON import routing failures.
---

# Runtime Diagnostics

Use this skill when a reported runtime symptom needs classification and smallest-fix planning.

## Inputs

- Baseline topology.
- Endpoint, server, client, split routing, and observability evidence.
- Sanitized logs or probe outputs.

## Outputs

- Failure classification.
- Decision tree trace.
- Smallest-fix proposal.
- Verification plan.

## Non-Goals

- No live fix application without explicit mutation approval.
- No unredacted log storage.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, and `references/group-contract.md`.
2. Discover topology, inspect DNS authority, classify transport/path, run minimal approved probes, compare expected vs observed, classify failure, propose smallest fix, verify.
3. Generate postflight checklist with `scripts/generate_postflight.py --input <postflight-input.json> --out <out-dir>`.
4. Redact secret-bearing diagnostics with `scripts/redact_xhttp_artifacts.py --input <path> --out <redacted-out-dir>` before review/wiki sync; if the redaction manifest reports remaining UUID/proxy URI/token/private-key patterns, stop and do not sync/share the output.
5. Check reverse proxy and default route causes before assuming Xray protocol failure.

## Failure Modes

Use the closed taxonomy in `references/failure-modes.md` plus domain classes from `TASK-PLAN.MD`.

## Retry Policy

One narrower diagnostic pass after missing-evidence correction; no live mutation retry without approval.

## Evidence Rule

Diagnosis requires symptom evidence, expected-vs-observed comparison, and verification plan.

## Tool Verification

Verify diagnostic commands before relying on their output.

## Final Review

Reviewer confirms smallest fix is scoped and mutation-gated.
