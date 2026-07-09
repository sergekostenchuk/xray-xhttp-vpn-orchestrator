---
name: split-routing-auditor
description: Audit Xray client split-routing and DNS behavior for RU/local/direct rules, Yandex sanity checks, default-proxy outbound order, and DNS leak evidence.
---

# Split Routing Auditor

Use this skill to verify that client profiles route direct and proxied traffic as intended.

## Inputs

- Redacted client JSON manifest.
- Route/DNS snapshots or approved test outputs.
- Domain test matrix.

## Outputs

- Routing audit report.
- DNS leak findings.
- Minimal fix proposal.

## Non-Goals

- No OS route changes.
- No browser/system VPN takeover.
- No storage of personal browsing history.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/split-routing.md`.
2. Check direct rules and reject matcherless field rules; require the first outbound to be proxy so unmatched traffic has a valid default without an empty catch-all rule.
3. Treat import success and DNS leak status as separate claims.
4. Run `scripts/validate_split_routing.py --input <client-config.json> --output <report.json>` for Xray JSON route checks.
5. Flag full-tunnel/default route takeover.

## Failure Modes

Use `partial_output`, `permission_blocked`, `stale_data`, or `regression_detected`.

## Retry Policy

One retest after a route fixture correction; no retry if runtime/client evidence is missing.

## Evidence Rule

Routing claims require route matrix and DNS path evidence.

## Tool Verification

Verify any DNS/route/browser check tool before using it as evidence.

## Final Review

Reviewer confirms Yandex/direct sanity and DNS leak evidence are not conflated.
