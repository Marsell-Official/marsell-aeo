#!/usr/bin/env python3
"""The 1.x command, kept working: python score_answers.py answers.json [--domain d] [--prev old.json] [--format json|markdown]

It now runs `aeo.py score`. Use that directly for the HTML report, --labels and the other options.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from marsell_aeo.cli import main  # noqa: E402
from marsell_aeo.score import host_matches, load_snapshot, normalize_host, score_answers  # noqa: E402,F401


def translate(argv):
    out = ["score"]
    if "--format" not in argv:
        out += ["--format", "json"]  # the 1.x default
    out += ["md" if arg == "markdown" else arg for arg in argv]
    return out


if __name__ == "__main__":
    raise SystemExit(main(translate(sys.argv[1:])))
