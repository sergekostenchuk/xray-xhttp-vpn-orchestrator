# Publication Notes

This directory is prepared as a sanitized GitHub release candidate. It has not been pushed to GitHub.

Before public publication:

1. Review `release/supported-targets.json`.
2. Decide repository visibility and license.
3. Run `python3 xray-xhttp-vpn-orchestrator/scripts/run_all_checks.py --skill-path xray-xhttp-vpn-orchestrator --workspace /tmp/xray-xhttp-release-checks`.
4. Run a sanitation scan over this directory and the generated archive.
5. Do not add private `workbench/`, `secrets/`, runtime installs, or generated client artifacts.

Current local release-candidate checks are summarized in:

- `release/run-all-checks-summary.json`
- `release/single-container-check.json`
- `release/sanitation-report.json`

The full raw run-all-checks output is intentionally not committed because it contains local absolute paths in command traces.
