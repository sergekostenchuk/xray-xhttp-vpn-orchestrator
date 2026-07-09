#!/usr/bin/env python3
"""Deterministic fixture-integrity runner for XHTTP skill meta-evals.

This runner validates the local `evals/meta-evals.json` contract. It does not
pretend to execute an independent model. Behavioral claims still require real
with-skill/baseline executor outputs.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any


STOPWORDS = {
    "a",
    "an",
    "and",
    "as",
    "before",
    "does",
    "for",
    "is",
    "it",
    "no",
    "not",
    "of",
    "or",
    "the",
    "to",
    "with",
    "without",
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def load_json(path: Path) -> Any:
    return json.loads(read(path))


def keywords(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-zA-Z0-9_-]{4,}", text.lower())
        if token not in STOPWORDS
    }


def validate_assertion(assertion: dict[str, Any], expected_text: str) -> dict[str, Any]:
    errors: list[str] = []
    for field in ("id", "text", "failure_mode"):
        if assertion.get(field) in (None, ""):
            errors.append(f"assertion missing {field}")
    text_keys = keywords(str(assertion.get("text", "")))
    failure_keys = set(str(assertion.get("failure_mode", "")).lower().replace("_", " ").split())
    expected_keys = keywords(expected_text)
    if text_keys and not (text_keys & expected_keys) and not (failure_keys & expected_keys):
        errors.append("assertion text/failure_mode has no keyword overlap with expected output")
    return {
        "id": assertion.get("id"),
        "passed": not errors,
        "errors": errors,
    }


def validate_eval(skill_path: Path, item: dict[str, Any]) -> dict[str, Any]:
    eval_id = item.get("id")
    errors: list[str] = []
    prompt_path = skill_path / str(item.get("prompt_file", ""))
    assertions_path = skill_path / str(item.get("assertions_file", ""))
    fixture_dir = skill_path / str(item.get("fixture_dir", ""))
    expected_path = fixture_dir / "expected-output.md"

    for label, path in (("prompt_file", prompt_path), ("assertions_file", assertions_path), ("expected-output.md", expected_path)):
        if not path.exists():
            errors.append(f"{label} missing: {path.relative_to(skill_path)}")

    assertions: list[dict[str, Any]] = []
    expected_text = ""
    if assertions_path.exists():
        raw = load_json(assertions_path)
        if not isinstance(raw, list) or not raw:
            errors.append("assertions_file must contain a non-empty list")
        else:
            assertions = raw
    if expected_path.exists():
        expected_text = read(expected_path)
        if len(expected_text.strip()) < 40:
            errors.append("expected-output.md is too small to grade")

    assertion_results = [validate_assertion(assertion, expected_text) for assertion in assertions]
    assertion_failures = [result for result in assertion_results if not result["passed"]]
    errors.extend(f"{result['id']}: {error}" for result in assertion_failures for error in result["errors"])
    passed = not errors
    return {
        "eval_id": eval_id,
        "name": item.get("name"),
        "passed": passed,
        "errors": errors,
        "assertions": assertion_results,
        "summary": {
            "passed": sum(1 for result in assertion_results if result["passed"]),
            "failed": sum(1 for result in assertion_results if not result["passed"]),
            "total": len(assertion_results),
        },
    }


def run(skill_path: Path, meta_evals_path: Path, workspace: Path) -> dict[str, Any]:
    started = time.time()
    workspace.mkdir(parents=True, exist_ok=True)
    meta = load_json(meta_evals_path)
    items = meta.get("evals") or []
    results = [validate_eval(skill_path, item) for item in items]
    assertions_total = sum(result["summary"]["total"] for result in results)
    assertions_passed = sum(result["summary"]["passed"] for result in results)
    report = {
        "runtime_mode": "deterministic_fixture_integrity",
        "behavioral_model_execution": False,
        "skill_name": meta.get("skill_name"),
        "eval_count": len(results),
        "assertions_total": assertions_total,
        "assertions_passed": assertions_passed,
        "pass_rate": round(assertions_passed / assertions_total, 4) if assertions_total else 0.0,
        "duration_seconds": round(time.time() - started, 4),
        "results": results,
        "blocked_release_claim": "Behavioral with-skill/baseline executor outputs are still required for production-ready behavioral claims.",
    }
    (workspace / "meta-eval-report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate XHTTP meta-eval fixture integrity")
    parser.add_argument("--skill-path", required=True, type=Path)
    parser.add_argument("--meta-evals", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    args = parser.parse_args()
    report = run(args.skill_path.resolve(), args.meta_evals.resolve(), args.workspace.resolve())
    print(json.dumps({key: report[key] for key in ("runtime_mode", "eval_count", "assertions_total", "assertions_passed", "pass_rate")}, indent=2, sort_keys=True))
    return 0 if report["assertions_total"] and report["assertions_total"] == report["assertions_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
