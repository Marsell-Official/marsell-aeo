#!/usr/bin/env python3
"""The 1.x command, kept working: python site_check.py https://example.com [--format json|markdown]

It now runs `aeo.py check`. Use that directly for the HTML report, --fail-on and the other options.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from marsell_aeo.cli import main  # noqa: E402


def translate(argv):
    out = ["check"]
    if "--format" not in argv:
        out += ["--format", "json"]  # the 1.x default
    out += ["md" if arg == "markdown" else arg for arg in argv]
    return out


if __name__ == "__main__":
    raise SystemExit(main(translate(sys.argv[1:])))
