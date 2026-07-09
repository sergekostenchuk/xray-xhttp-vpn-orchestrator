# DNS Workflow

## Path A: Read-Only Diagnosis

- Collect target domains/subzones.
- Inspect NS/A/AAAA/CNAME/MX/TXT records.
- Identify authoritative provider and zone cut.
- Protect root, www, mail, and unrelated TXT records by default.
- Produce an authority packet.

## Path B: Manual Instructions

Use when API authority, token scope, or provider support is unknown. Output exact record instructions, propagation checks, and rollback notes.

## Path C: API Provisioning

Allowed only after authority packet, scoped token name, dry-run, explicit approval, before-state capture, propagation check, and rollback plan.

