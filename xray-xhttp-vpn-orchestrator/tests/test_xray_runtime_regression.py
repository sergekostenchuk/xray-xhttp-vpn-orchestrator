#!/usr/bin/env python3
"""Security and policy tests for the pinned Xray runtime gate."""

from __future__ import annotations

import json
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from run_xray_runtime_regression import (
    RuntimeGateError,
    acquire_archive,
    extract_runtime,
    load_policy,
    sanitize_text,
    sha256_file,
)


POLICY = Path(__file__).resolve().parents[1] / "references" / "xray-compatibility-matrix.json"


def test_checked_in_policy_is_exact_and_official() -> None:
    policy = load_policy(POLICY)
    assert policy["release"]["tag"] == "v26.3.27"
    assert set(policy["artifacts"]) == {"darwin-arm64", "linux-amd64"}


def test_floating_release_policy_is_rejected() -> None:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    policy["release"]["tag"] = "latest"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "policy.json"
        path.write_text(json.dumps(policy), encoding="utf-8")
        try:
            load_policy(path)
        except RuntimeGateError as exc:
            assert exc.failure_mode == "security_blocked"
        else:
            raise AssertionError("floating release policy was accepted")


def test_report_sanitizer_removes_client_secrets_and_paths() -> None:
    synthetic_uuid = "123e4567-e89b-12d3" + "-a456-426614174000"
    raw = f"vless://secret@example.test id={synthetic_uuid} /private/work/config.json"
    clean = sanitize_text(raw, {"/private/work": "<workspace>"})
    assert "vless://" not in clean
    assert "123e4567" not in clean
    assert "/private/work" not in clean


def test_sha256_is_deterministic() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fixture.bin"
        path.write_bytes(b"xray-runtime-gate")
        assert sha256_file(path) == sha256_file(path)


def test_checksum_mismatch_is_security_blocked() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "Xray-test.zip"
        archive.write_bytes(b"not-the-approved-archive")
        artifact = {
            "archive_name": archive.name,
            "download_url": "https://example.invalid/Xray-test.zip",
            "sha256": "0" * 64,
        }
        try:
            acquire_archive(artifact, Path(tmp) / "cache", archive)
        except RuntimeGateError as exc:
            assert exc.failure_mode == "security_blocked"
            assert "checksum mismatch" in str(exc)
        else:
            raise AssertionError("checksum mismatch was accepted")


def test_archive_missing_runtime_data_is_security_blocked() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "Xray-test.zip"
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr("xray", b"fixture")
        try:
            extract_runtime(archive, Path(tmp) / "runtime")
        except RuntimeGateError as exc:
            assert exc.failure_mode == "security_blocked"
            assert "geoip.dat" in str(exc)
        else:
            raise AssertionError("incomplete runtime archive was accepted")


def test_archive_missing_binary_is_security_blocked() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "Xray-test.zip"
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr("geoip.dat", b"fixture")
        try:
            extract_runtime(archive, Path(tmp) / "runtime")
        except RuntimeGateError as exc:
            assert exc.failure_mode == "security_blocked"
            assert "xray" in str(exc)
        else:
            raise AssertionError("archive without the Xray binary was accepted")
