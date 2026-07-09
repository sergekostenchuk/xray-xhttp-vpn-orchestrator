#!/usr/bin/env python3
"""Regression tests for redaction, DNS authority gates, and deploy planning."""

from __future__ import annotations

import json
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from cloudflare_dns_records import plan_or_apply
from deploy_xray_xhttp_server import deploy
from generate_xray_build_package import write_build_package
from redact_xhttp_artifacts import redact_path


def test_redaction_removes_proxy_uri_and_uuid() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        secret_uuid = str(uuid.uuid4())
        src = root / "secret"
        src.mkdir()
        (src / "vless-uri.txt").write_text(
            f"vless://{secret_uuid}@fi-vpn.public.test:443?type=xhttp&security=tls#iphone\n",
            encoding="utf-8",
        )
        (src / "clash-mihomo.yaml").write_text(f"uuid: {secret_uuid}\n", encoding="utf-8")
        report = redact_path(src, root / "redacted")
        assert report["status"] == "passed", json.dumps(report, indent=2)
        redacted_text = "\n".join(path.read_text(encoding="utf-8") for path in (root / "redacted").rglob("*") if path.is_file())
        assert secret_uuid not in redacted_text
        assert "vless://" not in redacted_text


def test_cloudflare_apply_requires_authority_packet() -> None:
    packet = {
        "zone_id": "zone123",
        "fqdn": "fi-vpn.public.test",
        "type": "A",
        "content": "8.8.8.8",
    }
    report = plan_or_apply(packet, apply=True, token_env="MISSING_TOKEN_FOR_TEST")
    assert report["status"] == "blocked_missing_authority", json.dumps(report, indent=2)


def test_cloudflare_apply_accepts_authority_before_token_gate() -> None:
    packet = {
        "zone_id": "zone123",
        "fqdn": "fi-vpn.public.test",
        "type": "A",
        "content": "8.8.8.8",
    }
    authority = {
        "provider": "cloudflare",
        "authoritative": True,
        "zone_id": "zone123",
        "zone_name": "fi-vpn.public.test",
        "checked_at": "2026-07-09T00:00:00Z",
    }
    report = plan_or_apply(packet, apply=True, token_env="MISSING_TOKEN_FOR_TEST", authority=authority)
    assert report["authority_status"] == "passed", json.dumps(report, indent=2)
    assert report["status"] == "blocked_missing_token", json.dumps(report, indent=2)


def test_deploy_dry_run_plans_remote_validation_steps() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        package_dir = root / "pkg"
        packet = {
            "server_facts": {
                "domain": "fi-vpn.public.test",
                "port": 443,
                "xhttp_path": "/api/v1/events",
                "xhttp_host": "fi-vpn.public.test",
                "xhttp_mode": "packet-up",
                "security": "none",
                "unix_socket": "/dev/shm/fi-xrxh.socket",
                "users": [{"id": str(uuid.uuid4()), "email": "phone-user@fi-example"}],
            }
        }
        decision = write_build_package(packet, package_dir)
        assert decision["status"] == "working_artifact"

        class Args:
            pass

        args = Args()
        args.package_dir = package_dir
        args.host = "fi-vpn.public.test"
        args.user = "root"
        args.port = 22
        args.identity_file = None
        args.remote_xray_config = "/usr/local/etc/xray/config.json"
        args.nginx_location_path = "/etc/nginx/snippets/xray-xhttp.conf"
        args.remote_workdir = "/tmp"
        args.remote_backup_root = "/root"
        args.reload_services = False
        args.apply = False
        args.acknowledge_live_mutation = False
        report = deploy(args)
        assert report["status"] == "planned", json.dumps(report, indent=2)
        commands = "\n".join(step["command"] for step in report["steps"])
        assert "xray run -test" in commands
        assert "nginx -t" in commands
