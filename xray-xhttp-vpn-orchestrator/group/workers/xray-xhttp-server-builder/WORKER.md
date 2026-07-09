---
name: xray-xhttp-server-builder
description: Draft and verify server-side Xray/VLESS/XHTTP patterns including nginx TLS/H2 socket packet-up, direct TLS/H3 stream-one, buffering, rate limits, and rollback gates.
---

# Xray XHTTP Server Builder

Use this skill to draft or review server-side endpoint config plans after endpoint inventory exists.

## Inputs

- Endpoint model.
- Sanitized server baseline.
- Rollback packet.

## Outputs

- Redacted config plan.
- Validation command plan.
- Service health evidence requirements.

## Non-Goals

- No service writes, reloads, restarts, or package changes without explicit approval and deploy-script evidence.
- No secret storage.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, and `references/group-contract.md`.
2. Check reverse proxy risks before blaming Xray: `limit_req`, buffering, upstream timeout, socket lifecycle, ALPN.
3. Generate private build packages with `scripts/generate_xray_build_package.py --input <server-facts.json> --out <private-out-dir>`.
4. Validate generated config with `scripts/validate_xray_server_config.py <private-out-dir>/server/config.json --output <report.json>`.
5. Plan or apply approved VPS deployment with `scripts/deploy_xray_xhttp_server.py --package-dir <private-build-dir> --host <vps> --output <deploy-report.json>`. Dry-run is default; live mutation requires `--apply --acknowledge-live-mutation`, and service reload requires explicit `--reload-services`.
6. Require remote `nginx -t` and `xray run -test` before any reload.
7. Keep FI/DE patterns evidence-bound; raw UUID/client JSON stays outside source.

## Failure Modes

Use `partial_output`, `permission_blocked`, `stale_data`, `schema_mismatch`, or `regression_detected`.

## Retry Policy

One forward-fix for invalid redacted config fixture before review.

## Evidence Rule

Server change acceptance requires before-state, config diff, validation output, post-check, and rollback proof.

## Tool Verification

Verify `nginx`, `xray`, SSH, or fixture validators before using their output as evidence. `passed_static` is not a live server proof.

The build package generator supports nginx public `443` to local Xray XHTTP over localhost or Unix socket, arbitrary-length per-device users, `packet-up`/`stream-up`/`stream-one`/`auto` modes, rollback notes, and client-export handoff input. It blocks missing UUIDs unless `--generate-uuid` is explicitly used for new private identities and returns a resolution hint when UUID facts are missing.

## Final Review

No production-ready server claim without real validation and rollback evidence.
