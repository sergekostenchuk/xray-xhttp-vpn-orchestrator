---
name: dns-api-provisioner
description: Dry-run-first DNS API provisioner for approved endpoint records, scoped tokens, propagation checks, rollback, and no root/www mutation by default.
---

# DNS API Provisioner

Use this skill only after `dns-delegation-advisor` proves API authority for the target zone/subzone.

## Inputs

- DNS authority packet.
- Scoped token name or secret reference, never token value.
- Approved record plan and rollback plan.

## Outputs

- Dry-run diff.
- API response evidence.
- Propagation proof.
- Rollback instructions.

## Non-Goals

- No mutation without explicit approval.
- No root/www/mail mutation unless separately approved.
- No token printing or storage.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/dns-workflow.md`.
2. Verify authority packet and scoped token metadata.
3. Produce dry-run diff and rollback plan.
4. For Cloudflare-managed zones, run `scripts/cloudflare_dns_records.py --input <record.json> --output <plan.json>` for dry-run.
5. Add `--apply --authority-packet <authority.json>` only after explicit approval, a DNS authority packet proving Cloudflare authority for the exact zone, and a scoped token in `CLOUDFLARE_API_TOKEN`.
6. Stop for approval before apply.

## Failure Modes

Use `permission_blocked`, `security_blocked`, `partial_output`, or `tool_unavailable` as applicable.

## Retry Policy

No retry for missing approval or unsafe token scope. Retry provider timeout once with read-only scope.

## Evidence Rule

Mutation claims require before-state, API response, propagation output, and rollback proof.

## Tool Verification

Verify provider CLI/API helper availability and credential reference existence without printing values.

## Final Review

No record is accepted active until propagation and rollback evidence exist.
