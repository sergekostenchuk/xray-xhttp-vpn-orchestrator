---
name: observability-netmon-planner
description: Plan privacy-preserving observability from device identity to Xray access logs, stats API, router signatures, Netmon ingestion, and alerts.
---

# Observability Netmon Planner

Use this skill to design monitoring for the skill group without wiring live telemetry by default.

## Inputs

- Device/profile identity model.
- Xray log/stats availability evidence.
- Router telemetry contract.
- Netmon ingestion requirements.

## Outputs

- Monitoring schema.
- Alert plan.
- Privacy and retention policy.
- Integration task list.

## Non-Goals

- No live Netmon wiring.
- No raw telemetry publication.
- No storage of real UUIDs or private identifiers.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/observability.md`.
2. Map device to `vpn_profile_email`, logs/stats, router signature, Netmon, and alert surface.
3. Generate observability plans with `scripts/generate_netmon_plan.py --input <endpoint-inventory.json> --output <plan.json>`.
4. State clearly that direct split traffic is invisible to VPS logs.

## Failure Modes

Use `partial_output` for unavailable telemetry, `security_blocked` for privacy risk, and `permission_blocked` for missing Netmon/router access.

## Retry Policy

One schema revision after reviewer feedback; no live integration retry without approval.

## Evidence Rule

Monitoring claims require access.log email evidence, stats API evidence, and router/Netmon evidence for direct-path traffic.

## Tool Verification

Verify Netmon CLI/API/file contract before claiming integration support.

## Final Review

Reviewer confirms privacy policy and retention rules before integration.
