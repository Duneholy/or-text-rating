#!/usr/bin/env python3
"""Build a fresh OR Rating page and open it in your default browser."""

import argparse
import os
from pathlib import Path
import sys
import webbrowser

import rating


def data_directory():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "OR Rating"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "OR Rating"
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "or-rating"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="override the HTML snapshot path")
    parser.add_argument("--no-browser", action="store_true", help="generate the snapshot only")
    args = parser.parse_args()
    page = (args.output or data_directory() / "ranking.html").resolve()
    try:
        page.parent.mkdir(parents=True, exist_ok=True)
        status = rating.main(["--output", str(page)])
        if status:
            return status
        if not args.no_browser and not webbrowser.open(page.as_uri()):
            print("Open the HTML path above in your browser.", file=sys.stderr)
        return 0
    except OSError as error:
        print(f"OR Rating: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    status = main()
    if status and sys.platform == "win32" and getattr(sys, "frozen", False) and sys.stdin.isatty():
        try:
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(status)
