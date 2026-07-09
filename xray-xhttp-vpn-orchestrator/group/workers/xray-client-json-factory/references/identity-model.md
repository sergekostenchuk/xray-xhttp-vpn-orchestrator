# Device/Profile Identity Model

Principle:

```text
1 physical device = 1 VLESS UUID/email per server/profile
```

Store only redacted or referenced secret material in docs:

- `physical_device`
- `vpn_profile_identity`
- `uuid_secret_ref`
- `endpoint_id`
- `router_signature`
- `client_platform`
- `client_app_version`
- `config_hash`
- lifecycle timestamps

Detect `identity_conflict` when one UUID/email appears from multiple devices, signatures, or profiles.

