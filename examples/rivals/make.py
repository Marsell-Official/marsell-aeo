#!/usr/bin/env python3
"""Make this folder's page again: start three demo sites, check each, put them side by side.

    python examples/rivals/make.py            # into this folder
    python examples/rivals/make.py some/dir   # somewhere else

None of these roasters exists. Each site runs on this computer, so the check reaches it at an address such as
http://127.0.0.1:52114. This page is published for other people to read, so each address is written as a name
nobody can register (RFC 2606 keeps .example for this). Every finding is the check's own: the address is the
one thing changed.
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
from marsell_aeo import compare, sitecheck  # noqa: E402

# The first is "you"; the others are the rivals it is put beside.
SITES = [
    ("northsidecoffee.example", demo_site.NORTHSIDE),
    ("harborroasters.example", demo_site.HARBOR),
    ("tincupcoffee.example", demo_site.TINCUP),
]


def check(name: str, site: dict) -> dict:
    """The crawl check of one demo site, with the local address written as its made-up one."""
    server = demo_site.start(site=site)
    local = f"127.0.0.1:{server.server_address[1]}"
    try:
        report = sitecheck.audit_site(f"http://{local}", archetype="dtc")
    finally:
        server.shutdown()
        server.server_close()
    text = json.dumps(report, ensure_ascii=False).replace(f"http://{local}", f"https://{name}").replace(local, name)
    if "127.0.0.1" in text:
        raise SystemExit("The local address is still somewhere in the result; this script no longer covers every form of it.")
    return json.loads(text)


def checks() -> list:
    return [check(name, site) for name, site in SITES]


def write(folder: Path) -> dict:
    sites = checks()
    folder.mkdir(parents=True, exist_ok=True)
    for (name, _), site in zip(SITES, sites):
        (folder / f"{name}.json").write_text(json.dumps(site, indent=2, ensure_ascii=False), encoding="utf-8")
    data = compare.build(sites)
    (folder / "compare.md").write_text(compare.markdown(data), encoding="utf-8")
    (folder / "compare.html").write_text(compare.html_page(data), encoding="utf-8")
    return data


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    result = write(out)
    print("\n".join(result["verdict"]) + f"\nwrote the three checks, compare.md and compare.html in {out}")
