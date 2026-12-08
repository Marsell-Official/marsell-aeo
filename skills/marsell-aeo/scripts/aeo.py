#!/usr/bin/env python3
"""marsell-aeo, run straight from a checkout: python aeo.py check https://example.com

Standard library only, Python 3.9 or later. `python aeo.py --help` lists the commands.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from marsell_aeo.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
