#!/usr/bin/env python3
"""Generate a private Xray VPS build package from structured facts."""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path

from xhttp_facts import FactError, reject_placeholders, validate_domain, validate_uuid, write_json

REQUIRED = ["domain", "port", "xhttp_path", "xhttp_host", "xhttp_mode"]
TLS_REQUIRED = ["certificate_file", "key_file"]
UUID_RESOLUTION_HINT = "Provide users[].uuid/id for existing identities, or rerun with --generate-uuid only when creating new private per-device identities."


def normalize_users(facts: dict, generate_uuid: bool = False) -> tuple[list[dict], list[str], bool]:
    users = []
    generated = False
    raw_users = facts.get("users")
    if isinstance(raw_users, list) and raw_users:
        for index, user in enumerate(raw_users):
            row = dict(user)
            email = row.get("email")
            user_uuid = row.get("id") or row.get("uuid")
            if not email:
                return [], [f"users[{index}].email"], generated
            if not user_uuid and generate_uuid:
                user_uuid = str(uuid.uuid4())
                generated = True
            if not user_uuid:
                return [], [f"users[{index}].uuid"], generated
            row["id"] = validate_uuid(str(user_uuid), f"users[{index}].uuid")
            row["email"] = str(email)
            users.append({"id": row["id"], "email": row["email"]})
        return users, [], generated

    user_uuid = facts.get("uuid") or facts.get("id")
    if not user_uuid and generate_uuid:
        user_uuid = str(uuid.uuid4())
        generated = True
    if not user_uuid:
        return [], ["uuid or users[].uuid"], generated
    return [
        {
            "id": validate_uuid(str(user_uuid)),
            "email": facts.get("client_email") or "primary",
        }
    ], [], generated


def missing_fields(facts: dict, generate_uuid: bool = False) -> list[str]:
    missing = [key for key in REQUIRED if facts.get(key) in (None, "")]
    if facts.get("security", "none") == "tls":
        missing.extend([key for key in TLS_REQUIRED if facts.get(key) in (None, "")])
    try:
        _, user_missing, _ = normalize_users(facts, generate_uuid=generate_uuid)
    except FactError as exc:
        user_missing = exc.messages
    return missing + user_missing


def build_server_config(facts: dict) -> dict:
    domain = facts["domain"]
    users, _, _ = normalize_users(facts, generate_uuid=False)
    security = facts.get("security", "none")
    stream = {
        "network": "xhttp",
        "security": security,
        "xhttpSettings": {
            "path": facts["xhttp_path"],
            "host": facts["xhttp_host"],
            "mode": facts["xhttp_mode"],
        },
    }
    if security == "tls":
        stream["tlsSettings"] = {
            "serverName": facts.get("sni", domain),
            "alpn": facts.get("alpn", ["http/1.1"]),
            "certificates": [
                {
                    "certificateFile": facts["certificate_file"],
                    "keyFile": facts["key_file"],
                }
            ],
        }
    inbound: dict = {
        "tag": facts.get("inbound_tag", "vless-xhttp-443"),
        "protocol": "vless",
        "settings": {
            "clients": users,
            "decryption": "none",
        },
        "streamSettings": stream,
    }
    if facts.get("unix_socket"):
        inbound["listen"] = facts["unix_socket"]
    else:
        inbound["listen"] = facts.get("listen", "127.0.0.1" if security == "none" else "0.0.0.0")
        inbound["port"] = int(facts["port"])
    return {
        "log": {"loglevel": facts.get("loglevel", "warning")},
        "inbounds": [inbound],
        "outbounds": [
            {"tag": "direct", "protocol": "freedom"},
            {"tag": "block", "protocol": "blackhole"},
        ],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {"type": "field", "protocol": ["bittorrent"], "outboundTag": "block"}
            ],
        },
    }


def build_nginx_location(facts: dict) -> str:
    if facts.get("unix_socket"):
        upstream = f"http://unix:{facts['unix_socket']}"
    else:
        upstream = f"http://{facts.get('xray_host', '127.0.0.1')}:{facts.get('xray_port', facts['port'])}"
    return "\n".join(
        [
            f"location {facts['xhttp_path']} {{",
            f"    proxy_pass {upstream};",
            "    proxy_http_version 1.1;",
            "    proxy_set_header Host $host;",
            "    proxy_set_header Connection \"\";",
            "    proxy_buffering off;",
            "    proxy_request_buffering off;",
            "    proxy_read_timeout 1h;",
            "    proxy_send_timeout 1h;",
            "    client_max_body_size 0;",
            "}",
            "",
        ]
    )


def write_build_package(packet: dict, out_dir: Path, generate_uuid: bool = False) -> dict:
    facts = packet.get("server_facts", packet)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        reject_placeholders(facts, allow_fixture=bool(packet.get("fixture_mode") or packet.get("allow_test_fixtures")))
        if facts.get("domain"):
            validate_domain(str(facts["domain"]), "domain")
        if facts.get("xhttp_host"):
            validate_domain(str(facts["xhttp_host"]), "xhttp_host")
        users, user_missing, generated = normalize_users(facts, generate_uuid=generate_uuid)
        if not user_missing:
            facts = dict(facts)
            facts["users"] = users
    except FactError as exc:
        blocked = {
            "packet_version": "xray-xhttp-build.2026-07-09.v2",
            "mode": "private_vps_build",
            "selected_recipe": packet.get("recipe_id", "xray-xhttp-443"),
            "missing_facts": exc.messages,
            "resolution_hint": UUID_RESOLUTION_HINT,
            "status": exc.status,
        }
        write_json(out_dir / "build-decision.json", blocked)
        return blocked

    missing = missing_fields(facts, generate_uuid=generate_uuid)
    if missing:
        blocked = {
            "packet_version": "xray-xhttp-build.2026-07-09.v2",
            "mode": "private_vps_build",
            "selected_recipe": packet.get("recipe_id", "xray-xhttp-443"),
            "missing_facts": missing,
            "resolution_hint": UUID_RESOLUTION_HINT if any("uuid" in item for item in missing) else "Fill the missing server facts and rerun.",
            "status": "blocked_missing_facts",
        }
        write_json(out_dir / "build-decision.json", blocked)
        return blocked

    server_dir = out_dir / "server"
    server_dir.mkdir(exist_ok=True)
    config = build_server_config(facts)
    write_json(server_dir / "config.json", config)
    (server_dir / "nginx-xhttp-location.conf").write_text(build_nginx_location(facts), encoding="utf-8")
    (server_dir / "apply.md").write_text(
        "# Apply\n\nThe package is ready for dry-run deployment with `scripts/deploy_xray_xhttp_server.py`. Live VPS mutation still requires explicit operator approval, SSH target facts, backup, remote `xray run -test`, `nginx -t`, and rollback evidence.\n",
        encoding="utf-8",
    )
    (server_dir / "validate.md").write_text(
        "# Validate\n\nRun JSON parser, placeholder scan, and `xray run -test -config config.json` when `xray` is available.\n",
        encoding="utf-8",
    )
    (server_dir / "rollback.md").write_text(
        "# Rollback\n\nRestore the previous Xray config backup and restart the service only after confirming local console access.\n",
        encoding="utf-8",
    )

    client_input = {
        "recipe_id": packet.get("recipe_id", "xray-xhttp-443"),
        "server_facts": {
            "profile_name": facts.get("profile_name", "xray-xhttp"),
            "address": facts["domain"],
            "country_code": facts.get("country_code") or facts.get("countryCode"),
            "country": facts.get("country"),
            "region": facts.get("region"),
            "location": facts.get("location"),
            "port": int(facts["port"]),
            "users": facts["users"],
            "transport": "xhttp",
            "security": "tls",
            "sni": facts.get("sni", facts["domain"]),
            "fingerprint": facts.get("fingerprint", "chrome"),
            "alpn": facts.get("alpn", ["http/1.1"]),
            "xhttp": {
                "path": facts["xhttp_path"],
                "host": facts["xhttp_host"],
                "mode": facts["xhttp_mode"],
            },
        },
        "client_targets": packet.get("client_targets", ["v2rayN", "v2rayNG", "Nekoray", "Shadowrocket", "Streisand", "Happ", "Xray", "sing-box", "Clash-Mihomo"]),
        "routing_policy": packet.get("routing_policy", "full"),
        "dns_policy": packet.get("dns_policy", {}),
    }
    write_json(out_dir / "client-export-input.json", client_input)
    postflight = {
        "protocol": "xray-vless-xhttp-tls",
        "platforms": packet.get("platforms", []),
        "routing_policy": packet.get("routing_policy", "full"),
        "dns_policy": packet.get("dns_policy", {}),
        "ipv6_policy": packet.get("ipv6_policy", "ask_user"),
        "kill_switch_policy": packet.get("kill_switch_policy", "ask_user"),
    }
    write_json(out_dir / "postflight-input.json", postflight)
    decision = {
        "packet_version": "xray-xhttp-build.2026-07-09.v2",
        "mode": "private_vps_build",
        "selected_recipe": packet.get("recipe_id", "xray-xhttp-443"),
        "known_facts": sorted(REQUIRED + ["users"]),
        "missing_facts": [],
        "server_artifacts": ["server/config.json", "server/nginx-xhttp-location.conf", "server/apply.md", "server/validate.md", "server/rollback.md"],
        "client_artifacts": [],
        "generated_uuid_material": generated,
        "validation": [],
        "postflight": ["postflight-input.json"],
        "status": "working_artifact",
    }
    write_json(out_dir / "build-decision.json", decision)
    return decision


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate private Xray VPS build package")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--generate-uuid", action="store_true", help="Generate missing per-user UUIDs into the private output package.")
    args = parser.parse_args()

    packet = json.loads(args.input.read_text(encoding="utf-8"))
    result = write_build_package(packet, args.out, generate_uuid=args.generate_uuid)
    print(json.dumps({"status": result["status"], "out": str(args.out)}, indent=2))
    return 0 if result["status"] == "working_artifact" else 2


if __name__ == "__main__":
    raise SystemExit(main())
