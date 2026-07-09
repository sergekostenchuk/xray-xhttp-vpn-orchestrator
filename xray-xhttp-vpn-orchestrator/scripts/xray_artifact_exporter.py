#!/usr/bin/env python3
"""Deterministic Xray/VLESS client artifact exporter."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse, parse_qs

from xhttp_facts import FactError, reject_placeholders, validate_domain, validate_uuid, write_json


class ExportError(Exception):
    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__("missing required fields: " + ", ".join(missing))


def _first(data: dict, *names: str, default=None):
    for name in names:
        if name in data and data[name] not in (None, ""):
            return data[name]
    return default


def _first_vless_outbound(packet: dict) -> dict | None:
    if packet.get("protocol") == "vless":
        return packet
    for key in ("outbound", "xray_outbound"):
        value = packet.get(key)
        if isinstance(value, dict) and value.get("protocol") == "vless":
            return value
    for outbound in packet.get("outbounds") or []:
        if isinstance(outbound, dict) and outbound.get("protocol") == "vless":
            return outbound
    return None


def _first_vless_xhttp_inbound(packet: dict) -> dict | None:
    for inbound in packet.get("inbounds") or []:
        if not isinstance(inbound, dict) or inbound.get("protocol") != "vless":
            continue
        stream = inbound.get("streamSettings") or {}
        if stream.get("network") == "xhttp":
            return inbound
    return None


def _slug(value: str, fallback: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-")
    return slug[:80] or fallback


COUNTRY_ALIASES = {
    "AMERICA": "US",
    "CANADA": "CA",
    "DEUTSCHLAND": "DE",
    "FINLAND": "FI",
    "GERMANY": "DE",
    "HOLLAND": "NL",
    "NEDERLAND": "NL",
    "NETHERLANDS": "NL",
    "UNITEDSTATES": "US",
    "USA": "US",
}


RU_DIRECT_DOMAINS = (
    # Government.
    "gosuslugi.ru",
    "gu-st.ru",
    "esia.gosuslugi.ru",
    "dom.gosuslugi.ru",
    "lk.gosuslugi.ru",
    "nalog.ru",
    "mos.ru",
    "mosreg.ru",
    "rosreestr.gov.ru",
    "fssp.gov.ru",
    "gibdd.ru",
    # Banks and payments.
    "sberbank.ru",
    "alfabank.ru",
    "tinkoff.ru",
    "vtb.ru",
    "gazprombank.ru",
    "yoomoney.ru",
    "yookassa.ru",
    # Social and media.
    "vk.com",
    "vk.me",
    "vkontakte.ru",
    "userapi.com",
    "vk-cdn.net",
    "ok.ru",
    "rutube.ru",
    "kinopoisk.ru",
    "ivi.ru",
    "start.ru",
    "okko.tv",
    # Yandex, Mail.ru, and the RU ecosystem.
    "yandex.ru",
    "yandex.net",
    "ya.ru",
    "yastatic.net",
    "dzen.ru",
    "mail.ru",
    # Commerce and maps.
    "avito.ru",
    "2gis.ru",
    "2gis.com",
    "ozon.ru",
    "wildberries.ru",
    "pochta.ru",
)

RU_DIRECT_ZONE_PATTERNS = (
    "regexp:.*\\.ru$",
    "regexp:.*\\.su$",
    "regexp:.*\\.xn--p1ai$",
)


def _country_code_from_value(value) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    compact = re.sub(r"[^A-Za-z]+", "", text).upper()
    if compact in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[compact]
    if re.fullmatch(r"[A-Za-z]{2}", text):
        return text.upper()
    for token in re.split(r"[^A-Za-z]+", text):
        if not token:
            continue
        upper = token.upper()
        if upper in COUNTRY_ALIASES:
            return COUNTRY_ALIASES[upper]
        if re.fullmatch(r"[A-Z]{2}", upper):
            return upper
    return None


def _country_flag(country_code: str | None) -> str | None:
    if not country_code or not re.fullmatch(r"[A-Z]{2}", country_code):
        return None
    base = 0x1F1E6
    return "".join(chr(base + ord(char) - ord("A")) for char in country_code)


def _infer_country_code(facts: dict, identities: list[dict]) -> str | None:
    xhttp = facts.get("xhttp") if isinstance(facts.get("xhttp"), dict) else {}
    for key in ("country_code", "countryCode", "country", "region", "location", "profile_name", "name", "address", "server", "domain", "host", "sni"):
        code = _country_code_from_value(facts.get(key))
        if code:
            return code
    for key in ("host",):
        code = _country_code_from_value(xhttp.get(key))
        if code:
            return code
    for identity in identities:
        email = str(identity.get("email") or "")
        if "@" in email:
            code = _country_code_from_value(email.rsplit("@", 1)[1])
            if code:
                return code
    return None


def _with_country_flag(label: str, country_code: str | None) -> str:
    flag = _country_flag(country_code)
    clean = str(label).strip()
    if not flag or clean.startswith(flag):
        return clean
    if re.match(r"^[\U0001F1E6-\U0001F1FF]{2}", clean):
        return clean
    return f"{flag} {clean}"


def _as_users(rows: list[dict]) -> list[dict]:
    users: list[dict] = []
    for index, row in enumerate(rows):
        user_id = row.get("id") or row.get("uuid")
        if not user_id:
            continue
        email = row.get("email") or row.get("name") or row.get("profile_name") or f"device-{index + 1}"
        users.append({
            "id": user_id,
            "email": str(email),
            "profile_name": row.get("profile_name") or str(email),
        })
    return users


def facts_from_xray_outbound(outbound: dict) -> dict:
    vnext = ((outbound.get("settings") or {}).get("vnext") or [{}])[0]
    users = _as_users(vnext.get("users") or [])
    user = users[0] if users else {}
    stream = outbound.get("streamSettings") or {}
    tls = stream.get("tlsSettings") or {}
    xhttp = stream.get("xhttpSettings") or {}
    return {
        "profile_name": outbound.get("tag") or user.get("email") or "xray-xhttp",
        "address": vnext.get("address"),
        "port": vnext.get("port"),
        "uuid": user.get("id"),
        "users": users,
        "transport": stream.get("network", "xhttp"),
        "security": stream.get("security", "tls"),
        "sni": tls.get("serverName") or vnext.get("address"),
        "fingerprint": tls.get("fingerprint", "chrome"),
        "alpn": tls.get("alpn", ["http/1.1"]),
        "xhttp": {
            "path": xhttp.get("path"),
            "host": xhttp.get("host") or tls.get("serverName") or vnext.get("address"),
            "mode": xhttp.get("mode", "auto"),
        },
    }


def facts_from_xray_server_inbound(packet: dict, inbound: dict) -> dict:
    stream = inbound.get("streamSettings") or {}
    xhttp = stream.get("xhttpSettings") or {}
    tls = stream.get("tlsSettings") or {}
    public = dict(packet.get("public_facts") or {})
    settings = inbound.get("settings") or {}
    users = _as_users(settings.get("clients") or [])
    first_user = users[0] if users else {}
    public_domain = _first(public, "address", "domain", "fqdn", "server", "host")
    return {
        "profile_name": public.get("profile_name") or inbound.get("tag") or first_user.get("profile_name") or "xray-xhttp",
        "address": public_domain,
        "port": _first(public, "port", "server_port", default=inbound.get("port")),
        "uuid": first_user.get("id"),
        "users": users,
        "transport": stream.get("network", "xhttp"),
        "security": _first(public, "security", default="tls"),
        "sni": _first(public, "sni", "server_name", "serverName", default=tls.get("serverName") or public_domain),
        "fingerprint": _first(public, "fingerprint", "fp", default=tls.get("fingerprint", "chrome")),
        "alpn": _first(public, "alpn", default=tls.get("alpn", ["http/1.1"])),
        "xhttp": {
            "path": xhttp.get("path"),
            "host": _first(public, "xhttp_host", "host_header", default=xhttp.get("host") or public_domain),
            "mode": xhttp.get("mode", "auto"),
        },
        "public_facts_required_for_server_config": public_domain in (None, ""),
    }


def _source_facts(packet: dict) -> dict:
    outbound = _first_vless_outbound(packet)
    if outbound:
        return facts_from_xray_outbound(outbound)
    inbound = _first_vless_xhttp_inbound(packet)
    if inbound:
        return facts_from_xray_server_inbound(packet, inbound)
    facts = dict(packet.get("server_facts") or packet)
    public = packet.get("public_facts")
    if isinstance(public, dict):
        merged = dict(facts)
        for key, value in public.items():
            if value not in (None, ""):
                merged[key] = value
        facts = merged
    return facts


def _identity_rows(packet: dict, facts: dict) -> list[dict]:
    rows = packet.get("client_identities") or facts.get("client_identities") or facts.get("users")
    if isinstance(rows, list) and rows:
        return _as_users(rows)
    user_id = _first(facts, "uuid", "id")
    if user_id:
        return [{
            "id": user_id,
            "email": facts.get("client_email") or facts.get("email") or facts.get("profile_name") or "primary",
            "profile_name": facts.get("profile_name") or facts.get("client_email") or "xray-xhttp",
        }]
    return []


def normalize_profiles(packet: dict) -> list[dict]:
    allow_fixture = bool(packet.get("fixture_mode") or packet.get("allow_test_fixtures"))
    facts = _source_facts(packet)
    xhttp = dict(facts.get("xhttp") or {})
    tls = dict(facts.get("tls") or {})

    base = {
        "profile_name": _first(facts, "profile_name", "name", default="xray-xhttp"),
        "address": _first(facts, "address", "server", "domain", "host"),
        "port": _first(facts, "port", "server_port"),
        "transport": _first(facts, "transport", "network", default="xhttp"),
        "security": _first(facts, "security", default="tls"),
        "sni": _first(facts, "sni", "server_name", "serverName", default=_first(facts, "domain", "address")),
        "fingerprint": _first(facts, "fingerprint", "fp", default="chrome"),
        "alpn": _first(tls, "alpn", default=_first(facts, "alpn", default=["http/1.1"])),
        "xhttp_path": _first(xhttp, "path", default=_first(facts, "path")),
        "xhttp_host": _first(xhttp, "host", default=_first(facts, "xhttp_host", "host_header", "domain", "address")),
        "xhttp_mode": _first(xhttp, "mode", default=_first(facts, "mode", default="auto")),
        "routing_policy": _first(facts, "routing_policy", default=packet.get("routing_policy", "full")),
        "dns_policy": packet.get("dns_policy") or facts.get("dns_policy") or {},
    }

    missing = []
    for key in ("address", "port", "transport", "security"):
        if base[key] in (None, ""):
            missing.append(key)
    identities = _identity_rows(packet, facts)
    if not identities:
        missing.append("uuid or users[].uuid")
    country_code = _infer_country_code(facts, identities)
    base["country_code"] = country_code
    base["country_flag"] = _country_flag(country_code)
    if facts.get("public_facts_required_for_server_config") and not base["address"]:
        missing.append("public_facts.address for server-side Xray config export")
    if base["security"] == "tls" and not base["sni"]:
        missing.append("sni")
    if base["transport"] == "xhttp":
        for key in ("xhttp_path", "xhttp_host", "xhttp_mode"):
            if base[key] in (None, ""):
                missing.append(key)
    if missing:
        raise ExportError(missing)

    try:
        reject_placeholders(base, allow_fixture=allow_fixture)
        validate_domain(str(base["address"]), "address")
        if base["sni"]:
            validate_domain(str(base["sni"]), "sni")
        if base["xhttp_host"]:
            validate_domain(str(base["xhttp_host"]), "xhttp_host")
    except FactError as exc:
        raise ExportError([*exc.messages]) from exc

    base["port"] = int(base["port"])
    if isinstance(base["alpn"], str):
        base["alpn"] = [part.strip() for part in base["alpn"].split(",") if part.strip()]

    profiles: list[dict] = []
    for index, identity in enumerate(identities):
        profile = dict(base)
        profile["uuid"] = identity["id"]
        profile["email"] = identity["email"]
        profile["identity_index"] = index
        profile["identity_ref"] = _slug(identity.get("email") or f"device-{index + 1}", f"device-{index + 1}")
        raw_profile_name = identity.get("profile_name") or identity.get("email") or base["profile_name"]
        profile["profile_name"] = _with_country_flag(raw_profile_name, country_code)
        try:
            reject_placeholders(identity, allow_fixture=allow_fixture)
            validate_uuid(str(profile["uuid"]), f"users[{index}].uuid")
        except FactError as exc:
            raise ExportError([*exc.messages]) from exc
        profiles.append(profile)
    return profiles


def normalize_facts(packet: dict) -> dict:
    return normalize_profiles(packet)[0]


def build_vless_uri(facts: dict) -> str:
    params = {
        "encryption": "none",
        "security": facts["security"],
        "type": facts["transport"],
        "sni": facts["sni"],
        "fp": facts["fingerprint"],
    }
    if facts["alpn"]:
        params["alpn"] = ",".join(facts["alpn"])
    if facts["transport"] == "xhttp":
        params.update({
            "path": facts["xhttp_path"],
            "host": facts["xhttp_host"],
            "mode": facts["xhttp_mode"],
        })
    label = quote(facts["profile_name"], safe="")
    return f"vless://{facts['uuid']}@{facts['address']}:{facts['port']}?{urlencode(params)}#{label}"


def parse_vless_uri(uri: str) -> dict:
    parsed = urlparse(uri)
    if parsed.scheme != "vless":
        raise ValueError("URI scheme is not vless")
    if "@" not in parsed.netloc:
        raise ValueError("VLESS URI is missing user info")
    user, hostport = parsed.netloc.rsplit("@", 1)
    if ":" not in hostport:
        raise ValueError("VLESS URI is missing port")
    host, port = hostport.rsplit(":", 1)
    query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
    return {"uuid": user, "address": host, "port": int(port), "query": query, "label": parsed.fragment}


def build_xray_outbound(facts: dict) -> dict:
    stream = {
        "network": facts["transport"],
        "security": facts["security"],
        "tlsSettings": {
            "serverName": facts["sni"],
            "fingerprint": facts["fingerprint"],
            "alpn": facts["alpn"],
        },
    }
    if facts["transport"] == "xhttp":
        stream["xhttpSettings"] = {
            "path": facts["xhttp_path"],
            "host": facts["xhttp_host"],
            "mode": facts["xhttp_mode"],
        }
    return {
        "tag": facts["profile_name"],
        "protocol": "vless",
        "settings": {
            "vnext": [
                {
                    "address": facts["address"],
                    "port": facts["port"],
                    "users": [{"id": facts["uuid"], "encryption": "none"}],
                }
            ]
        },
        "streamSettings": stream,
    }


def build_default_dns_policy(facts: dict) -> dict:
    policy = facts.get("dns_policy") if isinstance(facts.get("dns_policy"), dict) else {}
    if policy:
        return policy
    return {
        "hosts": {},
        "servers": [
            "localhost",
            "https://1.1.1.1/dns-query",
            "https://8.8.8.8/dns-query",
        ],
        "queryStrategy": "UseIPv4",
    }


def build_split_routing_rules(proxy_tag: str) -> list[dict]:
    return [
        {
            "type": "field",
            "protocol": ["bittorrent"],
            "outboundTag": "block",
        },
        {
            "type": "field",
            "ip": ["geoip:private"],
            "outboundTag": "direct",
        },
        {
            "type": "field",
            "domain": [
                *(f"domain:{domain}" for domain in RU_DIRECT_DOMAINS),
                *RU_DIRECT_ZONE_PATTERNS,
            ],
            "outboundTag": "direct",
        },
        {
            "type": "field",
            "ip": ["geoip:ru"],
            "outboundTag": "direct",
        },
        {
            "type": "field",
            "ip": ["1.1.1.1", "8.8.8.8"],
            "port": "53",
            "network": "tcp,udp",
            "outboundTag": proxy_tag,
        },
    ]


def build_xray_full_split_client_config(facts: dict) -> dict:
    proxy = build_xray_outbound(facts)
    proxy_tag = f"proxy-xhttp-{facts['identity_ref']}"
    proxy["tag"] = proxy_tag
    return {
        "log": {"loglevel": "warning"},
        "dns": build_default_dns_policy(facts),
        "inbounds": [
            {
                "tag": "socks-in",
                "protocol": "socks",
                "listen": "127.0.0.1",
                "port": 10808,
                "settings": {"udp": True},
            },
            {
                "tag": "http-in",
                "protocol": "http",
                "listen": "127.0.0.1",
                "port": 10809,
                "settings": {},
            },
        ],
        "outbounds": [
            proxy,
            {"tag": "direct", "protocol": "freedom"},
            {"tag": "block", "protocol": "blackhole"},
        ],
        "routing": {
            "domainStrategy": "IPIfNonMatch",
            "rules": build_split_routing_rules(proxy_tag),
        },
        "remarks": {
            "profile_name": facts["profile_name"],
            "identity_ref": facts["identity_ref"],
            "email": facts["email"],
            "routing_policy": facts["routing_policy"],
            "country_code": facts.get("country_code"),
            "country_flag": facts.get("country_flag"),
            "generated_by": "xray-xhttp-vpn-orchestrator",
        },
    }


def build_sing_box_outbound(facts: dict) -> dict:
    outbound = {
        "type": "vless",
        "tag": facts["profile_name"],
        "server": facts["address"],
        "server_port": facts["port"],
        "uuid": facts["uuid"],
        "tls": {
            "enabled": facts["security"] == "tls",
            "server_name": facts["sni"],
            "utls": {"enabled": True, "fingerprint": facts["fingerprint"]},
            "alpn": facts["alpn"],
        },
    }
    if facts["transport"] == "xhttp":
        outbound["transport"] = {
            "type": "xhttp",
            "path": facts["xhttp_path"],
            "host": facts["xhttp_host"],
        }
    return outbound


def build_clash_mihomo_yaml(facts: dict) -> str:
    lines = [
        "proxies:",
        f"  - name: {json.dumps(facts['profile_name'])}",
        "    type: vless",
        f"    server: {facts['address']}",
        f"    port: {facts['port']}",
        f"    uuid: {facts['uuid']}",
        "    tls: true" if facts["security"] == "tls" else "    tls: false",
        f"    servername: {facts['sni']}",
        f"    client-fingerprint: {facts['fingerprint']}",
        f"    network: {facts['transport']}",
    ]
    if facts["transport"] == "xhttp":
        lines.extend([
            "    xhttp-opts:",
            f"      path: {json.dumps(facts['xhttp_path'])}",
            f"      host: {json.dumps(facts['xhttp_host'])}",
            f"      mode: {json.dumps(facts['xhttp_mode'])}",
        ])
    return "\n".join(lines) + "\n"


def artifact_entry(id_: str, client: str, fmt: str, path: str, status: str, works_for: list[str], warnings: list[str], identity_ref: str | None = None) -> dict:
    return {
        "id": id_,
        "identity_ref": identity_ref,
        "client": client,
        "platforms": ["iOS", "Android", "macOS", "Windows", "Linux"],
        "format": fmt,
        "path": path,
        "copy_into": client,
        "works_for": works_for if status in ("verified_by_tool", "evidence_supported") else [],
        "not_for": [],
        "requires_core": "current client/core with VLESS XHTTP support",
        "requires_client": "current target client; import must be tested when status is not verified_by_tool",
        "compatibility_status": status,
        "validation_status": "not_run",
        "evidence_ref": "client-export-matrix",
        "warnings": warnings,
    }


def write_identity_artifacts(facts: dict, identity_dir: Path, manifest_path_prefix: str) -> tuple[list[dict], str]:
    identity_dir.mkdir(parents=True, exist_ok=True)
    identity = facts["identity_ref"]
    artifacts: list[dict] = []
    vless_uri = build_vless_uri(facts)
    (identity_dir / "vless-uri.txt").write_text(vless_uri + "\n", encoding="utf-8")
    parse_vless_uri(vless_uri)
    artifacts.append(artifact_entry(
        f"{identity}-vless-uri",
        "v2rayN/v2rayNG-class URI import",
        "vless_uri",
        f"{manifest_path_prefix}/vless-uri.txt",
        "evidence_supported",
        ["v2rayN/v2rayNG-class clients with current Xray core and XHTTP support"],
        ["Client import not locally tool-verified."],
        identity,
    ))

    xray_outbound = build_xray_outbound(facts)
    (identity_dir / "xray-outbound.json").write_text(json.dumps(xray_outbound, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    artifacts.append(artifact_entry(
        f"{identity}-xray-outbound",
        "Xray outbound JSON",
        "xray_outbound_json",
        f"{manifest_path_prefix}/xray-outbound.json",
        "syntax_valid_only",
        [],
        ["Parser-valid JSON is not a live client import proof."],
        identity,
    ))

    full_split = build_xray_full_split_client_config(facts)
    (identity_dir / "xray-client-full-split.json").write_text(json.dumps(full_split, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    artifacts.append(artifact_entry(
        f"{identity}-xray-client-full-split",
        "Xray full client JSON with split routing",
        "xray_full_client_json",
        f"{manifest_path_prefix}/xray-client-full-split.json",
        "syntax_valid_only",
        ["Xray-family clients that import full JSON configs"],
        ["Parser-valid JSON and split-route shape are not a live client import/connect proof."],
        identity,
    ))

    sing_box = build_sing_box_outbound(facts)
    (identity_dir / "sing-box-outbound.json").write_text(json.dumps(sing_box, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    artifacts.append(artifact_entry(
        f"{identity}-sing-box-outbound",
        "sing-box outbound JSON",
        "sing_box_outbound_json",
        f"{manifest_path_prefix}/sing-box-outbound.json",
        "manual_import_required",
        [],
        ["XHTTP support in sing-box/SBOX-derived clients must be refreshed before claiming compatibility."],
        identity,
    ))

    yaml_text = build_clash_mihomo_yaml(facts)
    (identity_dir / "clash-mihomo.yaml").write_text(yaml_text, encoding="utf-8")
    artifacts.append(artifact_entry(
        f"{identity}-clash-mihomo",
        "Clash/Mihomo YAML",
        "clash_mihomo_yaml",
        f"{manifest_path_prefix}/clash-mihomo.yaml",
        "syntax_valid_only",
        [],
        ["YAML emitted for parser/static validation; actual Mihomo support depends on current build."],
        identity,
    ))
    return artifacts, vless_uri


def export_artifacts(packet: dict, out_dir: Path) -> dict:
    profiles = normalize_profiles(packet)
    out_dir.mkdir(parents=True, exist_ok=True)
    clients_dir = out_dir / "clients"
    clients_dir.mkdir(exist_ok=True)

    artifacts: list[dict] = []
    identities: list[dict] = []
    vless_uris: list[str] = []
    for profile in profiles:
        identity_dir = clients_dir / profile["identity_ref"]
        identity_artifacts, vless_uri = write_identity_artifacts(profile, identity_dir, f"clients/{profile['identity_ref']}")
        artifacts.extend(identity_artifacts)
        vless_uris.append(vless_uri)
        identities.append({
            "identity_ref": profile["identity_ref"],
            "email": profile["email"],
            "profile_name": profile["profile_name"],
            "artifact_dir": f"clients/{profile['identity_ref']}",
        })

    if len(profiles) == 1:
        # Backward-compatible aliases for existing single-device workflows.
        first = profiles[0]
        for filename in ("vless-uri.txt", "xray-outbound.json", "xray-client-full-split.json", "sing-box-outbound.json", "clash-mihomo.yaml"):
            src = clients_dir / first["identity_ref"] / filename
            (clients_dir / filename).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    (clients_dir / "vless-uris.txt").write_text("\n".join(vless_uris) + "\n", encoding="utf-8")

    requested_targets = packet.get("client_targets") or [
        "v2rayN",
        "v2rayNG",
        "Nekoray",
        "Shadowrocket",
        "Streisand",
        "Happ",
        "Xray",
        "sing-box",
        "Clash-Mihomo",
    ]
    target_matrix = {
        "matrix_version": "xray-xhttp-client-targets.2026-07-09.v1",
        "targets": requested_targets,
        "identities": [
            {
                **identity,
                "primary_artifact": f"{identity['artifact_dir']}/xray-client-full-split.json",
                "fallback_artifact": f"{identity['artifact_dir']}/vless-uri.txt",
                "recommended_imports": {
                    "v2rayN": f"{identity['artifact_dir']}/vless-uri.txt",
                    "v2rayNG": f"{identity['artifact_dir']}/vless-uri.txt",
                    "Nekoray": f"{identity['artifact_dir']}/vless-uri.txt",
                    "Shadowrocket": f"{identity['artifact_dir']}/vless-uri.txt",
                    "Streisand": f"{identity['artifact_dir']}/vless-uri.txt",
                    "Happ": f"{identity['artifact_dir']}/vless-uri.txt",
                    "Xray": f"{identity['artifact_dir']}/xray-client-full-split.json",
                    "sing-box": f"{identity['artifact_dir']}/sing-box-outbound.json",
                    "Clash-Mihomo": f"{identity['artifact_dir']}/clash-mihomo.yaml",
                },
            }
            for identity in identities
        ],
    }
    (clients_dir / "client-targets.json").write_text(json.dumps(target_matrix, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    artifacts.append(artifact_entry(
        "client-target-matrix",
        "Client target import matrix",
        "client_target_matrix",
        "clients/client-targets.json",
        "evidence_supported",
        ["machine-readable per-device import path selection"],
        ["Client UI import still requires device-side confirmation."],
        None,
    ))
    notes = [
        "# Import Notes",
        "",
        "- Use `clients/client-targets.json` as the authoritative per-device import map.",
        "- Primary Xray-family artifact: each identity's `xray-client-full-split.json` with endpoint, UUID, XHTTP transport, TLS/SNI/path/mode, DNS policy, RU/private direct rules, and proxy as the first/default outbound.",
        "- Fallback link artifact: each identity's `vless-uri.txt` for clients that only import VLESS links.",
        "- VLESS URI targets: v2rayN, v2rayNG, Nekoray, Shadowrocket, Streisand, Happ when the installed build supports VLESS XHTTP.",
        "- Xray-family custom clients: prefer each identity's `xray-client-full-split.json`; use `xray-outbound.json` only as a reusable outbound block.",
        "- sing-box-family clients: use each identity's `sing-box-outbound.json` only after checking current XHTTP support.",
        "- Clash/Mihomo: use each identity's `clash-mihomo.yaml` only after parser/client verification.",
        "- Record real import/connect evidence per physical device before claiming that client as verified.",
        "",
    ]
    (clients_dir / "import-notes.md").write_text("\n".join(notes), encoding="utf-8")
    artifacts.append(artifact_entry(
        "import-notes",
        "NekoBox/Karing/Streisand import notes",
        "import_notes",
        "clients/import-notes.md",
        "manual_import_required",
        [],
        ["Notes are not an importable config by themselves."],
    ))

    first_facts = profiles[0]
    manifest = {
        "manifest_version": "vpn-dpi-client-artifacts.2026-07-09.v2",
        "recipe_id": packet.get("recipe_id", "X1"),
        "server_facts_summary": {
            "address": first_facts["address"],
            "country_code": first_facts.get("country_code"),
            "country_flag": first_facts.get("country_flag"),
            "port": first_facts["port"],
            "transport": first_facts["transport"],
            "security": first_facts["security"],
            "sni": first_facts["sni"],
            "routing_policy": first_facts["routing_policy"],
        },
        "identities": identities,
        "primary_artifact_contract": "clients/<identity_ref>/xray-client-full-split.json",
        "fallback_artifact_contract": "clients/<identity_ref>/vless-uri.txt",
        "client_targets": requested_targets,
        "artifacts": artifacts,
        "validation": {"status": "not_run", "report": None},
    }
    (out_dir / "client-artifacts.manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Export deterministic Xray client artifacts")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--public-facts", type=Path, help="Public endpoint facts required when input is server-side Xray inbounds config.")
    args = parser.parse_args()

    packet = json.loads(args.input.read_text(encoding="utf-8"))
    if args.public_facts:
        packet["public_facts"] = json.loads(args.public_facts.read_text(encoding="utf-8"))
    try:
        manifest = export_artifacts(packet, args.out)
    except ExportError as exc:
        args.out.mkdir(parents=True, exist_ok=True)
        blocked = {"status": "blocked_missing_facts", "missing_facts": exc.missing}
        write_json(args.out / "client-artifacts.manifest.json", blocked)
        print(json.dumps(blocked, indent=2, sort_keys=True))
        return 2
    print(json.dumps({"status": "ok", "manifest": str(args.out / "client-artifacts.manifest.json"), "artifacts": len(manifest["artifacts"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
