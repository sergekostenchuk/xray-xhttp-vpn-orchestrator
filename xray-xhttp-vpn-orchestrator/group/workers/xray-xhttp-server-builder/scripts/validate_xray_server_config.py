#!/usr/bin/env python3
"""Worker entrypoint for Xray server config validation."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "validate_xray_server_config.py"), run_name="__main__")
