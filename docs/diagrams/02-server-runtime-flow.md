# Diagram 02: Server Runtime Flow

![Server runtime flow](images/02-server-runtime-flow.svg)

The intended XHTTP deployment pattern is:

```text
client -> endpoint:443 TLS/nginx -> XHTTP path -> local Xray socket -> direct internet
```

For the sanitized FI example:

```text
client -> fi-vpn.public.test:443 TLS/nginx -> /api/v1/events -> Xray Unix socket -> direct
```

The public package includes only public endpoint facts. It does not include raw UUIDs, generated client links, private keys, tokens, or raw server logs.

```mermaid
sequenceDiagram
  participant Device as Client device
  participant DNS as DNS / endpoint FQDN
  participant Nginx as nginx TLS 443
  participant Xray as Xray VLESS XHTTP
  participant Net as Internet
  Device->>DNS: resolve endpoint FQDN
  Device->>Nginx: TLS + XHTTP path
  Nginx->>Xray: proxy to local socket/upstream
  Xray->>Net: freedom/direct outbound
  Xray-->>Device: encrypted response path
```

Live mutation is gated. Dry-run is the default until the operator explicitly approves apply.
