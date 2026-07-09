#!/usr/bin/env python3
"""Unit tests for deterministic Xray artifact exporter."""

from __future__ import annotations

import json
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from xray_artifact_exporter import build_vless_uri, export_artifacts, normalize_facts, parse_vless_uri
from validate_client_artifacts import validate_manifest
from validate_split_routing import validate as validate_split_routing


def fixture() -> dict:
    generated_uuid = str(uuid.uuid4())
    return {
        "recipe_id": "fi-example-vpn-xhttp-443-test",
        "server_facts": {
            "profile_name": "FI XHTTP 443 Test",
            "address": "fi-vpn.public.test",
            "port": 443,
            "uuid": generated_uuid,
            "transport": "xhttp",
            "security": "tls",
            "sni": "fi-vpn.public.test",
            "fingerprint": "chrome",
            "alpn": ["http/1.1"],
            "xhttp": {
                "path": "/api/v1/events",
                "host": "fi-vpn.public.test",
                "mode": "packet-up"
            },
            "country_code": "FI"
        },
        "client_targets": ["v2rayN", "v2rayNG", "Nekoray", "Shadowrocket", "Streisand", "Happ", "Xray", "sing-box", "Clash-Mihomo"],
        "routing_policy": "split-ru-direct-default-proxy"
    }


def test_uri_roundtrip() -> None:
    facts = normalize_facts(fixture())
    uri = build_vless_uri(facts)
    parsed = parse_vless_uri(uri)
    assert parsed["uuid"] == facts["uuid"]
    assert parsed["address"] == facts["address"]
    assert parsed["port"] == facts["port"]
    assert parsed["query"]["type"] == "xhttp"
    assert parsed["query"]["path"] == "/api/v1/events"


def test_export_and_validate() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        manifest = export_artifacts(fixture(), out)
        assert len(manifest["artifacts"]) >= 5
        full_split = out / "clients" / "xray-client-full-split.json"
        assert full_split.exists()
        split_report = validate_split_routing(json.loads(full_split.read_text(encoding="utf-8")))
        assert split_report["status"] == "passed", json.dumps(split_report, indent=2)
        report = validate_manifest(out / "client-artifacts.manifest.json")
        assert report["status"] in ("passed", "passed_static"), json.dumps(report, indent=2)


def test_multi_device_export() -> None:
    packet = fixture()
    first_uuid = packet["server_facts"].pop("uuid")
    packet["server_facts"]["users"] = [
        {"id": first_uuid, "email": "phone-user@fi-example"},
        {"id": str(uuid.uuid4()), "email": "tablet-user@fi-example"},
        {"id": str(uuid.uuid4()), "email": "laptop-user@fi-example"},
        {"id": str(uuid.uuid4()), "email": "router-travel@fi-example"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        manifest = export_artifacts(packet, out)
        assert len(manifest["identities"]) == 4
        for identity in manifest["identities"]:
            assert (out / identity["artifact_dir"] / "vless-uri.txt").exists()
            assert (out / identity["artifact_dir"] / "xray-client-full-split.json").exists()
        target_matrix = json.loads((out / "clients" / "client-targets.json").read_text(encoding="utf-8"))
        for identity in target_matrix["identities"]:
            assert identity["primary_artifact"].endswith("/xray-client-full-split.json")
            assert identity["fallback_artifact"].endswith("/vless-uri.txt")
            assert identity["recommended_imports"]["Xray"].endswith("/xray-client-full-split.json")
        report = validate_manifest(out / "client-artifacts.manifest.json")
        assert report["status"] in ("passed", "passed_static"), json.dumps(report, indent=2)


def test_country_flag_from_explicit_country_code() -> None:
    packet = fixture()
    packet["server_facts"]["profile_name"] = "xhttp-443"
    packet["server_facts"]["address"] = "ca.public-vpn.test"
    packet["server_facts"]["sni"] = "ca.public-vpn.test"
    packet["server_facts"]["xhttp"]["host"] = "ca.public-vpn.test"
    packet["server_facts"]["country_code"] = "CA"
    facts = normalize_facts(packet)
    assert facts["country_code"] == "CA"
    assert facts["country_flag"] == "🇨🇦"
    assert facts["profile_name"].startswith("🇨🇦 ")


def test_country_flag_infers_from_profile_and_email() -> None:
    packet = fixture()
    packet["server_facts"].pop("uuid")
    packet["server_facts"].pop("country_code", None)
    packet["server_facts"]["profile_name"] = "NL XHTTP 443"
    packet["server_facts"]["users"] = [{"id": str(uuid.uuid4()), "email": "phone-user@nl"}]
    facts = normalize_facts(packet)
    assert facts["country_code"] == "NL"
    assert facts["country_flag"] == "🇳🇱"
    assert facts["profile_name"] == "🇳🇱 phone-user@nl"


def test_country_flag_is_not_duplicated() -> None:
    packet = fixture()
    packet["server_facts"]["country_code"] = "US"
    packet["server_facts"]["profile_name"] = "🇺🇸 US XHTTP 443"
    facts = normalize_facts(packet)
    assert facts["profile_name"].count("🇺🇸") == 1


def test_server_side_config_export_requires_public_facts() -> None:
    device_uuid = str(uuid.uuid4())
    packet = {
        "inbounds": [
            {
                "tag": "vless-xhttp-local",
                "protocol": "vless",
                "settings": {"clients": [{"id": device_uuid, "email": "phone-user@fi-example"}], "decryption": "none"},
                "streamSettings": {
                    "network": "xhttp",
                    "security": "none",
                    "xhttpSettings": {"path": "/api/v1/events", "host": "fi-vpn.public.test", "mode": "packet-up"},
                },
            }
        ],
        "public_facts": {"address": "fi-vpn.public.test", "port": 443, "sni": "fi-vpn.public.test", "security": "tls"},
    }
    facts = normalize_facts(packet)
    assert facts["uuid"] == device_uuid
    assert facts["address"] == "fi-vpn.public.test"
    assert facts["port"] == 443


def main() -> int:
    test_uri_roundtrip()
    test_export_and_validate()
    test_multi_device_export()
    test_country_flag_from_explicit_country_code()
    test_country_flag_infers_from_profile_and_email()
    test_country_flag_is_not_duplicated()
    test_server_side_config_export_requires_public_facts()
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
