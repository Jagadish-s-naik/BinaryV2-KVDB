"""Entry point when executed via `python -m tui` or `python tui`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tui.app import App


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="kvdb-tui",
        description="KVDB Studio - Visual Terminal UI & Management Dashboard",
    )
    parser.add_argument(
        "database",
        nargs="?",
        default=None,
        help="Path to the KVDB database file (.db). If omitted, auto-detects existing databases.",
    )
    args = parser.parse_args()

    app = App(args.database)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())

