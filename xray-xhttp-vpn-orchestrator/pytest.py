#!/usr/bin/env python3
"""Small zero-dependency pytest-compatible runner for this skill package.

It supports the test style used in this package: import `test_*.py` modules and
execute top-level callables named `test_*`. Failures return a non-zero status.
"""

from __future__ import annotations

import importlib.util
import inspect
import sys
import traceback
from pathlib import Path


def load_module(path: Path):
    module_name = path.stem
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def discover(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(path.rglob("test_*.py")))
        elif path.name.startswith("test_") and path.suffix == ".py":
            files.append(path)
    return files


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    targets = [Path(arg) for arg in args if not arg.startswith("-")]
    if not targets:
        targets = [Path("tests")]
    files = discover(targets)
    passed = 0
    failed = 0
    for path in files:
        try:
            module = load_module(path)
            for name, func in sorted(vars(module).items()):
                if name.startswith("test_") and callable(func) and not inspect.signature(func).parameters:
                    func()
                    print(f"PASSED {path}:{name}")
                    passed += 1
        except Exception:
            failed += 1
            print(f"FAILED {path}", file=sys.stderr)
            traceback.print_exc()
    print(f"{passed} passed, {failed} failed")
    return 0 if failed == 0 and files else 1


if __name__ == "__main__":
    raise SystemExit(main())
