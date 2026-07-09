#!/usr/bin/env python3
"""Run a fail-closed Xray parser regression against a pinned official release."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


OFFICIAL_RELEASE_PREFIX = "https://github.com/XTLS/Xray-core/releases/download/"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TAG_RE = re.compile(r"^v[0-9]+(?:\.[0-9]+){2}$")
UUID_RE = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
VLESS_RE = re.compile(r"vless://[^\s]+", re.IGNORECASE)


class RuntimeGateError(Exception):
    def __init__(self, message: str, failure_mode: str) -> None:
        self.failure_mode = failure_mode
        super().__init__(message)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize_text(text: str, replacements: dict[str, str] | None = None) -> str:
    clean = text
    for source, replacement in (replacements or {}).items():
        if source:
            clean = clean.replace(source, replacement)
    clean = UUID_RE.sub("<redacted-uuid>", clean)
    clean = VLESS_RE.sub("<redacted-vless-uri>", clean)
    return clean[-4000:]


def load_policy(path: Path) -> dict[str, Any]:
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeGateError(f"compatibility policy could not be loaded: {exc}", "security_blocked") from exc

    release = policy.get("release") or {}
    tag = str(release.get("tag", ""))
    if not TAG_RE.fullmatch(tag) or release.get("channel") != "stable":
        raise RuntimeGateError("compatibility policy must pin an exact stable vX.Y.Z release", "security_blocked")
    if release.get("source_url") != f"https://github.com/XTLS/Xray-core/releases/tag/{tag}":
        raise RuntimeGateError("release source URL is not the pinned official XTLS release", "security_blocked")

    artifacts = policy.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise RuntimeGateError("compatibility policy has no platform artifacts", "security_blocked")
    for platform_key, artifact in artifacts.items():
        if not isinstance(artifact, dict):
            raise RuntimeGateError(f"artifact policy is invalid for {platform_key}", "security_blocked")
        archive_name = str(artifact.get("archive_name", ""))
        sha256 = str(artifact.get("sha256", ""))
        expected_download = f"{OFFICIAL_RELEASE_PREFIX}{tag}/{archive_name}"
        if not archive_name or artifact.get("download_url") != expected_download:
            raise RuntimeGateError(f"artifact download URL is not exactly pinned for {platform_key}", "security_blocked")
        if artifact.get("checksum_source_url") != expected_download + ".dgst":
            raise RuntimeGateError(f"artifact checksum source is not exactly pinned for {platform_key}", "security_blocked")
        if not SHA256_RE.fullmatch(sha256):
            raise RuntimeGateError(f"artifact SHA-256 is invalid for {platform_key}", "security_blocked")
    return policy


def current_platform_key() -> str:
    system = sys.platform
    machine = platform.machine().lower()
    if system == "darwin" and machine in {"arm64", "aarch64"}:
        return "darwin-arm64"
    if system.startswith("linux") and machine in {"x86_64", "amd64"}:
        return "linux-amd64"
    raise RuntimeGateError(f"unsupported parser-gate platform: {system}/{machine}", "tool_unavailable")


def download_archive(
    url: str,
    destination: Path,
    *,
    attempts: int = 2,
    timeout_seconds: int = 30,
    opener=None,
) -> int:
    if attempts < 1:
        raise ValueError("attempts must be at least one")
    open_url = opener or urllib.request.urlopen
    request = urllib.request.Request(url, headers={"User-Agent": "xray-xhttp-runtime-gate/1"})
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        destination.unlink(missing_ok=True)
        try:
            with open_url(request, timeout=timeout_seconds) as response, destination.open("wb") as output:
                shutil.copyfileobj(response, output)
            return attempt
        except Exception as exc:
            destination.unlink(missing_ok=True)
            last_error = exc
    raise RuntimeGateError(
        f"pinned Xray artifact download failed after {attempts} attempts: {last_error}",
        "tool_unavailable",
    ) from last_error


def acquire_archive(artifact: dict[str, str], cache_dir: Path, supplied_archive: Path | None) -> tuple[Path, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    if supplied_archive:
        archive = supplied_archive.resolve()
        source = "caller_supplied_official_archive"
        if archive.name != artifact["archive_name"]:
            raise RuntimeGateError("supplied archive name does not match the pinned platform asset", "security_blocked")
    else:
        archive = cache_dir / artifact["archive_name"]
        source = "downloaded_from_pinned_official_url"
        if not archive.exists():
            partial = archive.with_suffix(archive.suffix + ".partial")
            download_archive(artifact["download_url"], partial)
            partial.replace(archive)
    actual = sha256_file(archive)
    if actual != artifact["sha256"]:
        raise RuntimeGateError(
            f"Xray archive checksum mismatch: expected {artifact['sha256']}, got {actual}",
            "security_blocked",
        )
    return archive, source


def extract_runtime(archive: Path, destination: Path) -> Path:
    required = {"xray", "geoip.dat"}
    destination.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(archive) as package:
            names = {Path(name).name: name for name in package.namelist() if not name.endswith("/")}
            missing = sorted(required - names.keys())
            if missing:
                raise RuntimeGateError(f"pinned archive lacks required files: {', '.join(missing)}", "security_blocked")
            for filename in sorted(required | {"geosite.dat"}):
                member = names.get(filename)
                if not member:
                    continue
                target = destination / filename
                with package.open(member) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
    except zipfile.BadZipFile as exc:
        raise RuntimeGateError("pinned Xray artifact is not a valid zip archive", "security_blocked") from exc
    binary = destination / "xray"
    binary.chmod(binary.stat().st_mode | 0o111)
    return binary


def run_process(args: list[str], cwd: Path, replacements: dict[str, str]) -> dict[str, Any]:
    proc = subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=False, timeout=60)
    return {
        "returncode": proc.returncode,
        "stdout": sanitize_text(proc.stdout, replacements),
        "stderr": sanitize_text(proc.stderr, replacements),
    }


def parser_result(binary: Path, config: Path, label: str, runtime_dir: Path, replacements: dict[str, str]) -> dict[str, Any]:
    result = run_process([str(binary), "run", "-test", "-config", str(config)], runtime_dir, replacements)
    return {
        "config_label": label,
        "config_sha256": sha256_file(config),
        "command": f"xray run -test -config <{label}>",
        **result,
    }


def run_gate(
    skill_path: Path,
    workspace: Path,
    policy_path: Path,
    supplied_archive: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    skill_path = skill_path.resolve()
    workspace = workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    policy = load_policy(policy_path)
    platform_key = current_platform_key()
    artifact = policy["artifacts"].get(platform_key)
    if not artifact:
        raise RuntimeGateError(f"no pinned artifact for {platform_key}", "tool_unavailable")
    archive, archive_source = acquire_archive(artifact, workspace / "cache", supplied_archive)

    with tempfile.TemporaryDirectory(prefix="xray-runtime-gate-", dir=workspace) as temp_name:
        temp_dir = Path(temp_name)
        runtime_dir = temp_dir / "runtime"
        private_dir = temp_dir / "private"
        binary = extract_runtime(archive, runtime_dir)
        replacements = {
            str(skill_path): "<skill>",
            str(workspace): "<workspace>",
            str(temp_dir): "<ephemeral>",
        }
        version = run_process([str(binary), "version"], runtime_dir, replacements)
        if version["returncode"] != 0:
            raise RuntimeGateError("verified Xray binary did not report a version", "tool_unavailable")
        if policy["release"]["tag"].removeprefix("v") not in version["stdout"]:
            raise RuntimeGateError("verified Xray binary version does not match the pinned tag", "security_blocked")

        build_dir = private_dir / "build"
        clients_dir = private_dir / "clients"
        build_fixtures = sorted((skill_path / "assets" / "examples").glob("*-xhttp-443-new-users-build-input.json"))
        if len(build_fixtures) != 1:
            raise RuntimeGateError(
                f"runtime gate requires exactly one sanitized build fixture, found {len(build_fixtures)}",
                "partial_output",
            )
        build = run_process(
            [
                sys.executable,
                str(skill_path / "scripts" / "generate_xray_build_package.py"),
                "--input",
                str(build_fixtures[0]),
                "--out",
                str(build_dir),
                "--generate-uuid",
            ],
            skill_path,
            replacements,
        )
        if build["returncode"] != 0:
            raise RuntimeGateError(f"sanitized build fixture generation failed: {build['stderr']}", "regression_detected")
        export = run_process(
            [
                sys.executable,
                str(skill_path / "scripts" / "export_xray_artifacts.py"),
                "--input",
                str(build_dir / "client-export-input.json"),
                "--out",
                str(clients_dir),
            ],
            skill_path,
            replacements,
        )
        if export["returncode"] != 0:
            raise RuntimeGateError(f"current client artifact generation failed: {export['stderr']}", "regression_detected")

        old = parser_result(
            binary,
            skill_path / "tests" / "fixtures" / "xray-empty-catch-all-invalid.json",
            "preserved-empty-catch-all-fixture",
            runtime_dir,
            replacements,
        )
        server = parser_result(binary, build_dir / "server" / "config.json", "generated-server-config", runtime_dir, replacements)
        client_paths = sorted((clients_dir / "clients").glob("*/xray-client-full-split.json"))
        if not client_paths:
            raise RuntimeGateError("generator produced no primary Xray client configs", "partial_output")
        clients = [
            parser_result(binary, path, f"generated-primary-client-{index}", runtime_dir, replacements)
            for index, path in enumerate(client_paths, start=1)
        ]

        old_failed_as_expected = old["returncode"] != 0 and "no effective fields" in (old["stdout"] + old["stderr"])
        fixed_passed = server["returncode"] == 0 and all(result["returncode"] == 0 for result in clients)
        status = "passed" if old_failed_as_expected and fixed_passed else "failed"
        report = {
            "schema_version": "xray-runtime-regression.2026-07-09.v1",
            "generated_at": now_iso(),
            "status": status,
            "failure_mode": None if status == "passed" else "regression_detected",
            "claim_scope": policy["claim_scope"],
            "ci_context": {
                "github_sha": os.environ.get("GITHUB_SHA"),
                "github_run_id": os.environ.get("GITHUB_RUN_ID"),
                "github_workflow": os.environ.get("GITHUB_WORKFLOW"),
            },
            "pin": {
                "tag": policy["release"]["tag"],
                "channel": policy["release"]["channel"],
                "platform": platform_key,
                "archive_name": artifact["archive_name"],
                "archive_sha256": artifact["sha256"],
                "checksum_source_url": artifact["checksum_source_url"],
                "download_url": artifact["download_url"],
                "archive_source": archive_source,
                "checksum_verified_before_execution": True,
            },
            "xray_version": version["stdout"].strip(),
            "results": {
                "preserved_invalid_fixture": old,
                "generated_server": server,
                "generated_primary_clients": clients,
            },
            "summary": {
                "preserved_invalid_fixture_failed_as_expected": old_failed_as_expected,
                "generated_server_passed": server["returncode"] == 0,
                "generated_primary_client_count": len(clients),
                "generated_primary_clients_passed": sum(result["returncode"] == 0 for result in clients),
            },
            "privacy": {
                "raw_generated_configs_persisted": False,
                "uuid_or_vless_uri_allowed_in_report": False,
            },
            "caveats": [
                "Parser validity does not prove live connectivity or intended route selection.",
                "Physical-client import and connection evidence remains a separate acceptance gate.",
                f"Compatibility is asserted only for the pinned {platform_key} artifact.",
            ],
        }
        serialized = json.dumps(report, sort_keys=True)
        if UUID_RE.search(serialized) or VLESS_RE.search(serialized):
            raise RuntimeGateError("sanitized runtime report still contains client secret material", "security_blocked")
        comparison = {
            "schema_version": "xray-old-vs-fixed.2026-07-09.v1",
            "status": status,
            "pinned_xray_tag": policy["release"]["tag"],
            "github_sha": os.environ.get("GITHUB_SHA"),
            "old_fixture": {
                "expected": "rejected_no_effective_fields",
                "returncode": old["returncode"],
                "matched_expected_failure": old_failed_as_expected,
                "config_sha256": old["config_sha256"],
            },
            "fixed_generated_artifacts": {
                "server_returncode": server["returncode"],
                "client_returncodes": [result["returncode"] for result in clients],
                "all_passed": fixed_passed,
            },
        }
        return report, comparison


def main() -> int:
    parser = argparse.ArgumentParser(description="Run pinned official Xray parser regression")
    parser.add_argument("--skill-path", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--archive", type=Path, help="Pinned official archive supplied by the caller; checksum is still mandatory")
    args = parser.parse_args()

    skill_path = args.skill_path.resolve()
    workspace = args.workspace.resolve()
    output = (args.output or workspace / "xray-client-config-test.json").resolve()
    policy_path = (args.policy or skill_path / "references" / "xray-compatibility-matrix.json").resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        report, comparison = run_gate(skill_path, workspace, policy_path, args.archive)
    except RuntimeGateError as exc:
        report = {
            "schema_version": "xray-runtime-regression.2026-07-09.v1",
            "generated_at": now_iso(),
            "status": "failed",
            "failure_mode": exc.failure_mode,
            "error": sanitize_text(str(exc), {str(skill_path): "<skill>", str(workspace): "<workspace>"}),
        }
        comparison = {
            "schema_version": "xray-old-vs-fixed.2026-07-09.v1",
            "status": "failed",
            "failure_mode": exc.failure_mode,
        }
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison_output = output.parent / "old-vs-fixed.json"
    comparison_output.write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "failure_mode": report.get("failure_mode")}, sort_keys=True))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
