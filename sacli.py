#!/usr/bin/env python3
"""Root CLI launcher: bind the stores once, then hand off to salad_studio.cli."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for _p in (ROOT, ROOT / "salad_studio"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run_salad_studio  # noqa: E402,F401  binds the stores first
from salad_studio import cli  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(cli.main())
