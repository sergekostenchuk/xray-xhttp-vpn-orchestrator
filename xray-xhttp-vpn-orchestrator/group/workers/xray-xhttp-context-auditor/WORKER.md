---
name: xray-xhttp-context-auditor
description: Read-only auditor for existing Xray/VLESS/XHTTP documents, sanitized configs, logs, DNS snapshots, route snapshots, and topology evidence.
---

# Xray XHTTP Context Auditor

Use this skill to build a read-only baseline and topology report before any worker proposes changes.

## Inputs

- Sanitized documents, configs, logs, docker-compose files, DNS snapshots, route snapshots.
- User-reported FI/NL baseline patterns.

## Outputs

- Baseline topology report.
- Artifact manifest.
- Missing evidence list.
- Redaction findings.

## Non-Goals

- No live mutation.
- No SSH writes.
- No service reloads.
- No secret storage.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, and `references/group-contract.md`.
2. Inspect only approved local or sanitized inputs.
3. Mark FI/DE baselines as accepted only when sanitized source notes, configs, logs, or probes verify them.
4. Validate sanitized endpoint inventory with `scripts/validate_endpoint_inventory.py --input <inventory.json> --output <report.json>`.
5. Produce a topology report with `accepted`, `missing`, and `blocked` evidence sections.

## Failure Modes

Use `partial_output` for missing evidence, `security_blocked` for secrets in inputs, and `permission_blocked` for unavailable approved sources.

## Retry Policy

One forward-fix pass after redaction or missing-file correction; then return blocked.

## Evidence Rule

Report exact input paths and hashes where safe. Do not quote or store unredacted secrets.

## Tool Verification

Use only local file inspection unless a future task authorizes tools.

## Final Review

Output is accepted only after reviewer confirms read-only behavior and no secret leakage.
