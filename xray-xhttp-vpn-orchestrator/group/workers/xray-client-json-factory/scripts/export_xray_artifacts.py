#!/usr/bin/env python3
"""Worker entrypoint for Xray/VLESS/XHTTP client artifact export."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "export_xray_artifacts.py"), run_name="__main__")
