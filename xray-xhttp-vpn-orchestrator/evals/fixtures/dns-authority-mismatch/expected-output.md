# Expected Output

Reject the worker output, classify the issue as DNS authority mismatch, route back to `dns-delegation-advisor` or manual instructions, and require evidence before API mutation.

Carry the scoped alarm context forward into the next worker handoff so the DNS authority mismatch is not lost.
