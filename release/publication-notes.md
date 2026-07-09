# Publication Notes

This directory is prepared as a sanitized GitHub/npm release package.

Before public publication or update:

1. Review `release/supported-targets.json`.
2. Decide repository visibility and license.
3. Run `python3 xray-xhttp-vpn-orchestrator/scripts/run_all_checks.py --skill-path xray-xhttp-vpn-orchestrator --workspace /tmp/xray-xhttp-release-checks`.
4. Run a sanitation scan over this directory and the generated archive.
5. Do not add private `workbench/`, `secrets/`, runtime installs, or generated client artifacts.

Version 0.1.2 is a local, unpublished corrective candidate. It removes the matcherless proxy catch-all rejected by Xray, keeps proxy as the first/default outbound, restores the documented RU/local direct-domain contract, rejects ineffective field rules statically, and adds a fail-closed official Xray parser gate pinned by tag and SHA-256.

The parser evidence covers generated server and primary Xray client configuration acceptance. It does not replace physical-client import/connect, live route-selection, DNS-leak, or traffic evidence. The corrective branch was committed and pushed for draft PR [#1](https://github.com/sergekostenchuk/xray-xhttp-vpn-orchestrator/pull/1); merge, tag, GitHub release, npm publication, and runtime installation remain separate approval-gated actions.

Current local release-candidate checks are summarized in:

- `release/run-all-checks-summary.json`
- `release/single-container-check.json`
- `release/sanitation-report.json`

The full raw run-all-checks output is intentionally not committed because it contains local absolute paths in command traces.
