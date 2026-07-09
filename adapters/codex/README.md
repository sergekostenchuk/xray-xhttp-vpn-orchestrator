# Codex Adapter

Install or copy `xray-xhttp-vpn-orchestrator/` as one skill folder under the Codex skills root.

Expected entrypoint:

```text
xray-xhttp-vpn-orchestrator/SKILL.md
```

Codex should see exactly one visible skill. Worker modules live under `group/workers/*/WORKER.md` and must not be installed as separate top-level skills.

Smoke checks:

```bash
python3 xray-xhttp-vpn-orchestrator/scripts/check_single_container_package.py xray-xhttp-vpn-orchestrator
python3 xray-xhttp-vpn-orchestrator/scripts/run_all_checks.py --skill-path xray-xhttp-vpn-orchestrator --workspace release-workbench/codex
```

