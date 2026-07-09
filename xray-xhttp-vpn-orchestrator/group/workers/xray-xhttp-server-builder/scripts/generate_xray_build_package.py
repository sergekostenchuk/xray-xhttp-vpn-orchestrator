#!/usr/bin/env python3
"""Worker entrypoint for private Xray/XHTTP server build packages."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "generate_xray_build_package.py"), run_name="__main__")
