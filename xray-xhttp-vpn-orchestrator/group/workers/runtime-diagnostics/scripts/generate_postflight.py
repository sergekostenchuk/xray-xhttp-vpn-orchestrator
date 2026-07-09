#!/usr/bin/env python3
"""Worker entrypoint for XHTTP postflight checklist generation."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "generate_postflight.py"), run_name="__main__")
