---
name: dns-endpoint-selector
description: Advisory endpoint-domain selector for Xray/VLESS/XHTTP builds, choosing owned root domain, owned subdomain, or FreeDNS fallback before DNS/server/client work.
---

# DNS Endpoint Selector

Use this worker when the endpoint FQDN is missing, ambiguous, or the user does not yet know whether to use an owned root domain, an owned subdomain, or a FreeDNS/shared-domain fallback.

## Inputs

- User goal, target region/server label, and intended client population.
- Candidate root domain or subdomain, if the user owns one.
- DNS provider facts when known, such as provider name and whether the zone is already delegated.
- FreeDNS fallback request, already-created FreeDNS hostname, and the environment variable name that will hold the update URL/token when DDNS update tooling is later used.
- Risk tolerance for root/www/mail impact and third-party shared-domain fallback.

## Outputs

- `endpoint-domain-decision.json` in the worker-owned workbench path.
- Human-readable risk warnings.
- Required DNS facts for `dns-delegation-advisor`.
- Downstream field mapping for endpoint inventory, server build, nginx/TLS, and client artifact export.

## Output Contract

`endpoint-domain-decision.json` must use this shape:

```json
{
  "status": "needs_user_choice|accepted|blocked_invalid_input",
  "strategy": "owned_root_domain|owned_subdomain|freedns_fallback",
  "endpoint_fqdn": "vpn.example.net",
  "dns_provider": "cloudflare|registrar|freedns|manual|unknown",
  "ownership_model": "operator_owned_zone|operator_owned_subzone|shared_third_party_domain",
  "apply_mode": "manual|provider_api_dry_run|provider_api_apply_after_approval|ddns_update_after_approval",
  "record_plan": [
    {
      "type": "A|AAAA|CNAME",
      "name": "vpn.example.net",
      "content_source": "server_ipv4|server_ipv6|target_hostname",
      "ttl": "auto|300"
    }
  ],
  "required_evidence": [
    "user_choice",
    "dns_authority_packet",
    "root_www_mail_impact_review",
    "risk_acknowledgement_when_freedns"
  ],
  "downstream_fields": {
    "server_facts.domain": "vpn.example.net",
    "server_facts.sni": "vpn.example.net",
    "server_facts.xhttp_host": "vpn.example.net",
    "nginx.server_name": "vpn.example.net",
    "client.endpoint": "vpn.example.net"
  },
  "secret_inputs": [
    {
      "kind": "freedns_update_url_env",
      "env_var_name": "FREEDNS_UPDATE_URL",
      "value_storage": "never_write_value_to_artifacts"
    }
  ],
  "warnings": []
}
```

Use synthetic example domains in documentation and tests. Do not copy real private endpoints into source, public packages, wiki, or release notes.

## Decision Policy

1. Prefer an owned subdomain when the user has a domain and wants a VPN endpoint without disturbing root/www/mail records.
2. Use an owned root domain only when the user explicitly accepts root/www/mail impact review and the DNS advisor later proves authority.
3. Offer FreeDNS/shared-domain fallback only when the user does not have a usable owned domain or subdomain, and warn that availability, reputation, account policy, and long-term control are weaker than an owned domain.

## Non-Goals

- No DNS mutation.
- No FreeDNS account creation.
- No registrar, Cloudflare, or FreeDNS web-panel login.
- No captcha bypass or HTML form automation.
- No server, router, nginx, Xray, client, or runtime mutation.
- No storage of FreeDNS update URLs, tokens, raw UUIDs, client links, private keys, or private server logs.

## Workflow

1. Read `references/production-skill-architecture.md`, `references/failure-modes.md`, `references/group-contract.md`, and `references/endpoint-domain-selection.md`.
2. Classify the user's domain situation as `owned_root_domain`, `owned_subdomain`, `freedns_fallback`, or `needs_user_choice`.
3. Produce `endpoint-domain-decision.json` with explicit downstream fields and required evidence.
4. If the user chooses FreeDNS, require an already-created hostname and record only the environment variable name for the update URL/token. Do not ask the user to paste the token into source or Markdown.
5. Hand off accepted decisions to `dns-delegation-advisor`; hand off mutation intent only after authority evidence and explicit approval.

## Failure Modes

Use `ambiguous_scope` when the user has not chosen a domain strategy, `permission_blocked` when root/www/mail impact or provider access needs approval, `security_blocked` when a token value would be stored, and `partial_output` when the decision lacks required downstream fields.

## Retry Policy

Ask for one narrower choice when the strategy is ambiguous. Do not retry provider or FreeDNS account actions because this worker is advisory only.

## Evidence Rule

An accepted decision requires a concrete endpoint FQDN, strategy, ownership model, apply mode, required evidence list, downstream field map, and warnings appropriate to the chosen strategy.

## Tool Verification

No external tools are required for this worker. DNS lookup and provider API checks belong to downstream workers.

## Final Review

Reviewer confirms that FreeDNS is framed as fallback, root/www/mail changes are not defaulted, the worker contains no `SKILL.md`, and no token-bearing FreeDNS URL appears in artifacts.
