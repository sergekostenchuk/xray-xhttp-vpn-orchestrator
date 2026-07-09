#!/usr/bin/env python3
"""Regression coverage for the matcherless Xray routing-rule failure."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_client_artifacts import validate_xray_full_client_json
from validate_split_routing import validate as validate_split_routing
from xray_artifact_exporter import build_xray_full_split_client_config, normalize_facts


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def generated_config() -> dict:
    packet = {
        "fixture_mode": True,
        "server_facts": {
            "profile_name": "DE XHTTP regression fixture",
            "address": "example.com",
            "port": 443,
            "uuid": str(uuid.uuid4()),
            "transport": "xhttp",
            "security": "tls",
            "sni": "example.com",
            "xhttp": {"path": "/fixture", "host": "example.com", "mode": "auto"},
        },
    }
    return build_xray_full_split_client_config(normalize_facts(packet))


def test_preserved_empty_catch_all_is_rejected() -> None:
    config = json.loads((FIXTURES / "xray-empty-catch-all-invalid.json").read_text(encoding="utf-8"))
    client_errors = validate_xray_full_client_json(config)
    split_report = validate_split_routing(config)
    assert any("no effective match fields" in error for error in client_errors)
    assert any("no effective match fields" in error for error in split_report["errors"])
    assert split_report["status"] == "failed"


def test_generated_config_has_valid_default_proxy_and_direct_contract() -> None:
    config = generated_config()
    assert config["outbounds"][0]["tag"].startswith("proxy")
    assert not validate_xray_full_client_json(config)
    split_report = validate_split_routing(config)
    assert split_report["status"] == "passed", json.dumps(split_report, indent=2)
    direct_domains = {
        domain
        for rule in config["routing"]["rules"]
        if rule.get("outboundTag") == "direct"
        for domain in rule.get("domain", [])
    }
    assert not any("google.com" in domain for domain in direct_domains)
    for rule in config["routing"]["rules"]:
        assert rule.keys() - {"type", "outboundTag"}
