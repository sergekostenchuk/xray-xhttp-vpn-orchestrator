#!/usr/bin/env python3
"""Redact secret-bearing Xray/XHTTP artifacts before review or wiki sync."""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

from xhttp_facts import redact_tree, load_json, write_json


TEXT_SUFFIXES = {".json", ".md", ".txt", ".yaml", ".yml", ".conf", ".log"}
PROXY_URI_RE = re.compile(r"(?i)\b(?:vless|trojan|ss)://[^\s\"'<>]+")
UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}\b")
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL)
TOKEN_RE = re.compile(r"(?i)\b(?:bearer\s+|token[=:]\s*|api[_-]?key[=:]\s*)([A-Za-z0-9._~+/=-]{16,})")
SECRET_LINE_RE = re.compile(r"(?im)^(\s*(?:uuid|id|password|passwd|secret|token|api[_-]?key|private[_-]?key|subscription|uri)\s*[:=]\s*)(.+)$")


def redact_text(text: str) -> str:
    text = PRIVATE_KEY_RE.sub("<redacted-private-key>", text)
    text = PROXY_URI_RE.sub("redacted://proxy-uri", text)
    text = TOKEN_RE.sub(lambda match: match.group(0).replace(match.group(1), "<redacted-token>"), text)
    text = SECRET_LINE_RE.sub(lambda match: f"{match.group(1)}<redacted>", text)
    text = UUID_RE.sub("<redacted-uuid>", text)
    return text


def sensitive_hits(text: str) -> list[str]:
    hits = []
    if PROXY_URI_RE.search(text):
        hits.append("proxy_uri")
    if UUID_RE.search(text):
        hits.append("uuid")
    if PRIVATE_KEY_RE.search(text):
        hits.append("private_key")
    if TOKEN_RE.search(text):
        hits.append("token")
    return hits


def redact_file(src: Path, dst: Path) -> dict:
    dst.parent.mkdir(parents=True, exist_ok=True)
    sha256 = hashlib.sha256(src.read_bytes()).hexdigest()
    if src.suffix.lower() == ".json":
        data = load_json(src)
        write_json(dst, redact_tree(data))
        dst.write_text(redact_text(dst.read_text(encoding="utf-8")), encoding="utf-8")
    elif src.suffix.lower() in TEXT_SUFFIXES:
        text = src.read_text(encoding="utf-8", errors="replace")
        dst.write_text(redact_text(text), encoding="utf-8")
    else:
        return {"source": str(src), "status": "skipped_binary", "sha256": sha256}

    redacted_text = dst.read_text(encoding="utf-8", errors="replace")
    hits = sensitive_hits(redacted_text)
    return {
        "source": str(src),
        "output": str(dst),
        "status": "failed_remaining_sensitive_patterns" if hits else "redacted",
        "remaining_sensitive_hits": hits,
        "sha256": sha256,
    }


def redact_path(src: Path, out_dir: Path) -> dict:
    entries = []
    if src.is_file():
        entries.append(redact_file(src, out_dir / src.name))
    else:
        for file_path in sorted(src.rglob("*")):
            if file_path.is_file():
                entries.append(redact_file(file_path, out_dir / file_path.relative_to(src)))
    failures = [entry for entry in entries if str(entry.get("status", "")).startswith("failed")]
    return {
        "report_version": "xray-xhttp-redaction.2026-07-09.v1",
        "source": str(src),
        "out_dir": str(out_dir),
        "status": "failed" if failures else "passed",
        "files": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Redact Xray/XHTTP artifact folder")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    report = redact_path(args.input, args.out)
    write_json(args.manifest or args.out / "redaction-manifest.json", report)
    print(f"{report['status']}: {args.out}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
