---
name: xray-endpoint-provisioner
description: Model and verify Xray/VLESS/XHTTP endpoint inventory, FQDN, TLS, ALPN, reverse proxy, XHTTP mode, and health-probe requirements.
---

# Xray Endpoint Provisioner

Use this skill to create or review endpoint inventory entries before server/client workers act.

## Inputs

- DNS readiness packet.
- Server inventory.
- Xray/client compatibility packet.

## Outputs

- Endpoint inventory entry.
- TLS/cert/ALPN probe plan.
- XHTTP mode compatibility decision.

## Non-Goals

- No live DNS or server mutation.
- No real UUID generation.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/endpoint-inventory.md`.
2. Separate endpoint FQDN from per-device user identity.
3. Use `xhttp-xray-watch` as external current-source gate for XHTTP/H2/H3/REALITY-sensitive claims.
4. Validate endpoint inventory with `scripts/validate_endpoint_inventory.py --input <inventory.json> --output <report.json>`.
5. Mark compatibility `unknown_not_enough_evidence` when versions are missing.

## Failure Modes

Use `stale_data` for current-source uncertainty, `partial_output` for missing endpoint evidence, and `ambiguous_scope` for mixed endpoint/user identity.

## Retry Policy

Refresh current-source checks once before blocking.

## Evidence Rule

Endpoint active claims require DNS, cert, ALPN, health probe, and compatibility evidence.

## Tool Verification

Verify local validators or planned probe tools before depending on them.

## Final Review

Reviewer confirms endpoint inventory uses redacted server IDs and no secret material.
