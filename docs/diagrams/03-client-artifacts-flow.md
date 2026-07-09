# Diagram 03: Client Artifacts Flow

![Client artifacts flow](images/03-client-artifacts-flow.svg)

The skill generates one artifact directory per physical device identity.

Primary artifact:

```text
clients/<identity_ref>/xray-client-full-split.json
```

Fallback artifact:

```text
clients/<identity_ref>/vless-uri.txt
```

Other emitted artifacts:

- `xray-outbound.json`
- `sing-box-outbound.json`
- `clash-mihomo.yaml`
- `client-targets.json`
- `client-artifacts.manifest.json`
- validation reports

```mermaid
flowchart LR
  facts["server facts + device identities"] --> build["generate_xray_build_package.py"]
  build --> export["export_xray_artifacts.py"]
  export --> full["per-device xray-client-full-split.json"]
  export --> uri["per-device vless-uri.txt fallback"]
  export --> outbounds["xray/sing-box/mihomo artifacts"]
  full --> validate["validate_client_artifacts.py + validate_split_routing.py"]
  uri --> validate
  outbounds --> validate
  validate --> smoke["real device import/connect smoke tests"]
```

Static validation can prove shape and parser correctness. It cannot replace real import/connect testing in v2rayN, v2rayNG, Nekoray, Shadowrocket, Streisand, Happ, or other clients.
