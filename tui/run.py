#!/usr/bin/env python3
"""Direct launcher for KVDB Studio TUI."""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root and src to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
for d in (ROOT_DIR, SRC_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

from tui.__main__ import main

if __name__ == "__main__":
    sys.exit(main())

