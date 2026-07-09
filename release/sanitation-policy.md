# Sanitation Policy

The public package may contain a sanitized FI endpoint example with public FQDN/IP and no credentials.

Do not publish:

- UUIDs or generated client JSON;
- VLESS/Trojan/Shadowsocks client links;
- bearer/API tokens;
- Cloudflare tokens or zone secrets;
- SSH keys, TLS private keys, certificates with private material;
- raw access/error logs;
- local absolute paths from the maintainer workstation;
- private workbench traces.

Allowed in public examples:

- public endpoint FQDN;
- public IP address;
- transport shape;
- reverse-proxy topology;
- placeholder/generic per-device emails without UUIDs;
- dry-run command examples.

