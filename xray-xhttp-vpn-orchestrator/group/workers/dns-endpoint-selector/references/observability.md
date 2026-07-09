# Observability Model

Target mapping:

```text
device -> vpn_profile_email -> VPS logs/stats -> router signature -> Netmon -> alerts
```

Direct traffic after split tunneling is invisible to the VPS. Router/device/Netmon telemetry is required for direct-path observability claims.

