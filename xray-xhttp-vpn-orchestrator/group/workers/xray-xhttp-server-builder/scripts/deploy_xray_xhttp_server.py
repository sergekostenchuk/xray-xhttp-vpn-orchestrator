#!/usr/bin/env python3
"""Worker wrapper for the root deploy_xray_xhttp_server.py helper."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "deploy_xray_xhttp_server.py"), run_name="__main__")
