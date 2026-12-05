#!/usr/bin/env python3
"""Build a fresh OR Rating page and open it in your default browser."""

import argparse
import os
from pathlib import Path
import sys
import webbrowser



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
    print("OR Rating is starting…", flush=True)
    import rating

    page = (args.output or data_directory() / "ranking.html").resolve()
    try:
        page.parent.mkdir(parents=True, exist_ok=True)
        status = rating.main(["--output", str(page)], progress=lambda line: print(line, flush=True))
        if status:
            if page.is_file():
                print(f"Previous snapshot: {page}", file=sys.stderr)
            return status
        if not args.no_browser:
            print(f"Opening the ranking: {page}", flush=True)
            if sys.platform == "win32":
                os.startfile(str(page))
            elif not webbrowser.open(page.as_uri()):
                print(f"Open this file in your browser: {page}", file=sys.stderr)
                return 1
        return 0
    except OSError as error:
        print(f"OR Rating: {error}", file=sys.stderr)
        if page.is_file():
            print(f"Open this file in your browser: {page}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    status = main()
    if status and sys.platform == "win32" and getattr(sys, "frozen", False) and sys.stdin.isatty():
        try:
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(status)
