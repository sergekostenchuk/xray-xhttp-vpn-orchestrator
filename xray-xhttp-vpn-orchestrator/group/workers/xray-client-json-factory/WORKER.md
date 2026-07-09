---
name: xray-client-json-factory
description: Generate per-device Xray/VLESS/XHTTP client artifacts with one UUID/email identity per physical device, full split-routing JSON, fallback import links, and secret lifecycle gates.
---

# Xray Client JSON Factory

Use this skill to draft client profile manifests, import artifacts, and identity plans for approved endpoints.

## Inputs

- Endpoint inventory.
- Physical device list of any length.
- Secret lifecycle contract.
- Split routing policy.

## Outputs

- Primary per-device `xray-client-full-split.json`.
- Fallback per-device `vless-uri.txt`.
- Redacted JSON manifest.
- Config hash.
- Secret storage instructions.
- Import checklist.

## Non-Goals

- No real UUID generation without approved secret lifecycle.
- No subscription URL publication.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/identity-model.md`.
2. Enforce one physical device equals one UUID/email per server/profile, with no hardcoded device-count limit.
3. Store only `uuid_secret_ref` and redacted hashes in docs.
4. Generate private artifacts with `scripts/export_xray_artifacts.py --input <server-facts-or-xray-json> --out <private-out-dir>`.
5. Validate generated artifacts with `scripts/validate_client_artifacts.py <private-out-dir>/client-artifacts.manifest.json --output <report.json>`.
6. Validate the primary Xray artifact with `scripts/validate_split_routing.py --input <private-out-dir>/clients/<identity_ref>/xray-client-full-split.json --output <report.json>`; reject every field rule without an effective matcher and require the proxy to be the first outbound for unmatched traffic.
7. Hand off runtime routing assertions to `split-routing-auditor`.

## Failure Modes

Use `security_blocked` for secret policy gaps, `partial_output` for missing device info, and `regression_detected` for duplicate identity.

## Retry Policy

One correction pass for duplicate or malformed manifest; no retry for missing secret approval.

## Evidence Rule

Client acceptance requires a redacted manifest, config hash, import support evidence, and acceptance by the pinned official Xray parser. Static validation alone is not runtime acceptance.

## Tool Verification

Verify JSON validator/parser before relying on generated manifests.

The exporter accepts structured facts, Xray outbound JSON, full Xray client config containing a VLESS outbound, or server-side Xray `inbounds` config when paired with `--public-facts`. It emits one artifact directory per identity, a machine-readable `clients/client-targets.json` import matrix for v2rayN/v2rayNG/Nekoray/Shadowrocket/Streisand/Happ/Xray/sing-box/Clash-Mihomo, primary `xray-client-full-split.json`, fallback `vless-uri.txt`, reusable Xray outbound JSON, sing-box outbound JSON, Clash/Mihomo YAML, notes, and a manifest. Missing UUID/domain/path/public endpoint facts returns `blocked_missing_facts`.

## Final Review

Reviewer confirms no real UUID or subscription URL exists in docs/evals/wiki.
