---
name: dns-delegation-advisor
description: Read-only DNS authority advisor for Xray/VLESS/XHTTP endpoint domains and subzones, with manual delegation instructions and root/www protection.
---

# DNS Delegation Advisor

Use this skill before any DNS provisioning path. It diagnoses where DNS authority actually lives and produces manual instructions when mutation is not authorized.

## Inputs

- Domain or subzone candidates.
- Approved read-only DNS command output or provider metadata.

## Outputs

- DNS authority packet.
- Manual DNS instructions.
- Root/www protection decision.

## Non-Goals

- No DNS API mutation.
- No token handling.
- No ACME issuance.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/dns-workflow.md`.
2. Inspect NS/A/AAAA/CNAME/MX/TXT evidence.
3. Identify the authoritative provider and zone cut.
4. Run `scripts/dns_authority_probe.py --input <dns-probe.json> --output <report.json>` for read-only checks when local DNS tools/network are allowed.
5. Refuse Cloudflare API assumptions unless Cloudflare is authoritative.

## Failure Modes

Use `partial_output` for incomplete DNS evidence and `ambiguous_scope` for unclear root/subzone intent.

## Retry Policy

Retry DNS lookup once with a narrower resolver/provider scope after timeout.

## Evidence Rule

Authority claims require dated command output or provider read-only metadata.

## Tool Verification

Check availability of `dig` or document fallback before planned DNS commands.

## Final Review

Manual instructions require reviewer confirmation that root/www/mail are protected by default.
