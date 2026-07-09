# Endpoint Domain Selection

Use this reference before DNS authority, server build, or client artifact work when the endpoint FQDN is missing, ambiguous, or the user does not yet have a domain strategy.

## Decision Ladder

1. Owned subdomain: recommended default when the operator owns a domain and wants to protect root, `www`, mail, and other existing records.
2. Owned root domain: acceptable only after explicit root/www/mail impact review and user approval.
3. FreeDNS/shared-domain fallback: allowed only when the operator has no usable owned domain or subdomain and accepts third-party shared-domain risks.

The endpoint selector does not prove DNS authority and does not mutate records. It only produces the normalized decision packet that downstream workers can verify and apply.

## Owned Subdomain Path

Use this when the user can create a dedicated name such as `vpn.example.net` or `fi.example.net`.

Required output:

- strategy: `owned_subdomain`
- ownership_model: `operator_owned_subzone` or `operator_owned_zone`
- apply_mode: `manual` or `provider_api_dry_run`
- downstream fields for server facts, SNI, nginx `server_name`, and client endpoint
- required evidence: user choice, DNS authority packet, propagation proof before live use

Risk note: changing a dedicated subdomain is lower blast radius than changing root or `www`, but authority and propagation must still be proven.

## Owned Root Domain Path

Use this only when the user explicitly wants the root domain itself as the VPN endpoint.

Required output:

- strategy: `owned_root_domain`
- root/www/mail impact warning
- separate approval requirement before any DNS mutation
- downstream fields set to the exact accepted root FQDN

Stop if the root domain hosts a website, mail, existing production service, or unknown records and the user has not accepted the impact review.

## FreeDNS Fallback Path

Use this only as a fallback when the user does not have a usable owned domain or subdomain.

Required output:

- strategy: `freedns_fallback`
- ownership_model: `shared_third_party_domain`
- endpoint_fqdn: already-created FreeDNS hostname
- dns_provider: `freedns`
- apply_mode: `manual` or `ddns_update_after_approval`
- secret_inputs: environment variable name only, never the update URL/token value
- warning that reputation, availability, naming control, provider policy, and recovery are weaker than an owned domain

Forbidden:

- FreeDNS account creation by the agent
- web-panel login
- captcha bypass
- HTML form scraping
- storing `sync.afraid.org/u/...`, `dynamic/update.php?...`, or equivalent update URL/token values in source, docs, wiki, workbench summaries, or public packages

FreeDNS DDNS update tooling, if implemented, must be dry-run-first and must read token-bearing values from environment variables at apply time only.

## Example Decision Packet

```json
{
  "status": "accepted",
  "strategy": "owned_subdomain",
  "endpoint_fqdn": "fi.example.net",
  "dns_provider": "manual",
  "ownership_model": "operator_owned_zone",
  "apply_mode": "manual",
  "record_plan": [
    {
      "type": "A",
      "name": "fi.example.net",
      "content_source": "server_ipv4",
      "ttl": "300"
    }
  ],
  "required_evidence": [
    "user_choice",
    "dns_authority_packet",
    "propagation_proof_before_live_use"
  ],
  "downstream_fields": {
    "server_facts.domain": "fi.example.net",
    "server_facts.sni": "fi.example.net",
    "server_facts.xhttp_host": "fi.example.net",
    "nginx.server_name": "fi.example.net",
    "client.endpoint": "fi.example.net"
  },
  "secret_inputs": [],
  "warnings": [
    "DNS authority and propagation must be verified before live use."
  ]
}
```

## Handoff

- To `dns-delegation-advisor`: pass the accepted FQDN, strategy, provider hint, and required evidence list.
- To `dns-api-provisioner`: pass only after authority proof and explicit mutation approval.
- To `xray-endpoint-provisioner`: pass accepted endpoint fields after DNS readiness is known or explicitly marked pending.
- To `xray-xhttp-server-builder` and `xray-client-json-factory`: pass only accepted downstream fields, never provider tokens.
