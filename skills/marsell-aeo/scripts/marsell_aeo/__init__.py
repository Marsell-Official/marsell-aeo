"""marsell-aeo: see what AI answer engines can read on a site and what they say about a business.

Standard library only. Python 3.9 or newer.
"""

import json
from pathlib import Path
from typing import Any

__version__ = "2.2.1"
REPO_URL = "https://github.com/Marsell-Official/marsell-aeo"


def read_json(path: Any) -> Any:
    """A JSON file in UTF-8, or in the UTF-16 that Windows PowerShell writes when output is sent to a file with `>`."""
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return json.loads(raw.decode("utf-16"))
    return json.loads(raw.decode("utf-8-sig"))
