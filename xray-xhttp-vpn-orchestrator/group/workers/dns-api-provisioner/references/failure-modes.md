# Failure Modes And Retry Policy

Closed taxonomy for this group:

- `tool_unavailable`: required local tool, script, MCP, API, browser, or runtime capability is missing.
- `permission_blocked`: user approval, filesystem permission, or account access is required.
- `timeout`: command, tool call, or worker run exceeded a practical time limit.
- `partial_output`: some artifacts exist, but required outputs or evidence are missing.
- `hallucinated_source`: output claims evidence that was not fetched, read, or generated.
- `stale_data`: source/version/client compatibility data may be outdated.
- `ambiguous_scope`: request can reasonably mean incompatible things.
- `schema_mismatch`: JSON/report/eval artifact does not match the expected schema.
- `security_blocked`: dependency, credential handling, or requested action is unsafe.
- `regression_detected`: an existing behavior, gate, or contract is weakened.

## Retry Limits

- `tool_unavailable`: verify once, then report missing/fallback.
- `permission_blocked`: no retry without new user input.
- `timeout`: retry once with narrower scope.
- `partial_output`: one forward-fix attempt before review.
- `schema_mismatch`: two correction attempts before escalation.
- `security_blocked`: no retry unless policy or dependency changes.
- `regression_detected`: reopen the responsible task.

