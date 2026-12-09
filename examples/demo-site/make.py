#!/usr/bin/env python3
"""Make this folder's report again: start the demo site, check it, write the files.

    python examples/demo-site/make.py            # into this folder
    python examples/demo-site/make.py some/dir   # somewhere else

The demo site runs on this computer, so the check reaches it at an address such as http://127.0.0.1:52114.
This report is published for other people to read, so that address is written as northsidecoffee.example,
a name nobody can register (RFC 2606 keeps .example for this). Every finding is the check's own: the address
is the one thing changed, and the tool has no check that depends on it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "skills" / "marsell-aeo" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "tests"))

import demo_site  # noqa: E402
from marsell_aeo import report_html, report_text, sitecheck  # noqa: E402

NAME = "northsidecoffee.example"


def check() -> dict:
    """The crawl check of the demo site, with the local address written as the made-up one."""
    server = demo_site.start()
    local = f"127.0.0.1:{server.server_address[1]}"
    try:
        site = sitecheck.audit_site(f"http://{local}", archetype="dtc")
    finally:
        server.shutdown()
        server.server_close()
    text = json.dumps(site, ensure_ascii=False).replace(f"http://{local}", f"https://{NAME}").replace(local, NAME)
    if "127.0.0.1" in text:
        raise SystemExit("The local address is still somewhere in the result; this script no longer covers every form of it.")
    return json.loads(text)


def write(folder: Path) -> dict:
    site = check()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "site.json").write_text(json.dumps(site, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "site.md").write_text(report_text.site_markdown(site), encoding="utf-8")
    (folder / "report.html").write_text(report_html.render(site=site), encoding="utf-8")
    return site


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    result = write(out)
    print(f"{result['summary']['verdict']}\nwrote site.json, site.md and report.html in {out}")
