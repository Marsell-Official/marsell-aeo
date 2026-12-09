"""A small badge for a README or a site's footer: whether AI engines can read the site, from a saved crawl check.

One self-contained SVG, the height of the badges a README already carries, so it sits in a row with them. The
badge says what the check's verdict says and nothing more: a site with no critical or high problem "can read",
anything else is named.
"""

from __future__ import annotations

import html
from typing import Dict

LABEL = "AI engines"
TONES = {"good": ("#eafa73", "#121216"), "bad": ("#ff6a4a", "#121216"), "unknown": ("#8b8d94", "#121216")}
INK, PAPER = "#121216", "#f3f2ec"

# How wide each character is in Verdana at 11px, the face README badges are set in. The text is given its measured
# length (textLength), so it fills the same space in whatever face the reader's machine has.
_WIDE = {
    " ": 3.9, "a": 6.6, "b": 6.9, "c": 5.7, "d": 6.9, "e": 6.6, "f": 3.9, "g": 6.9, "h": 7.0, "i": 3.0, "j": 3.8, "k": 6.5, "l": 3.0,
    "m": 10.7, "n": 7.0, "o": 6.7, "p": 6.9, "q": 6.9, "r": 4.7, "s": 5.7, "t": 4.3, "u": 7.0, "v": 6.5, "w": 9.0, "x": 6.5, "y": 6.5,
    "z": 5.8, "A": 7.5, "I": 4.6, ":": 5.0, ".": 4.0, ",": 4.0, "-": 5.0, "/": 5.0,
}
_DIGIT, _OTHER = 7.0, 7.6


def _width(text: str) -> float:
    return sum(_WIDE.get(ch, _DIGIT if ch.isdigit() else _OTHER) for ch in text)


def state(site: dict) -> Dict[str, str]:
    """What the badge says for this check: {label, message, tone}."""
    counts = site["summary"]["counts"]
    if any(c["id"] == "site_reachable" and c["status"] == "fail" for c in site["checks"]):
        return {"label": LABEL, "message": "the site did not answer", "tone": "unknown"}
    if counts["critical"]:
        return {"label": LABEL, "message": "shut out of part of this site", "tone": "bad"}
    if counts["high"]:
        n = counts["high"]
        return {"label": LABEL, "message": f"{n} high {'problem' if n == 1 else 'problems'} reading this site", "tone": "bad"}
    return {"label": LABEL, "message": "can read this site", "tone": "good"}


def svg(site: dict) -> str:
    said = state(site)
    fill, ink = TONES[said["tone"]]
    label, message = said["label"], said["message"]
    label_w, message_w = _width(label), _width(message)
    left = round(8 + 7 + 5 + label_w + 7)  # pad, the dot, a gap, the label, pad
    right = round(7 + message_w + 8)
    total = left + right
    spoken = html.escape(f"{label}: {message}", quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" viewBox="0 0 {total} 20" role="img" aria-label="{spoken}">'
        f"<title>{spoken}</title>"
        f'<clipPath id="r"><rect width="{total}" height="20" rx="5"/></clipPath>'
        f'<g clip-path="url(#r)"><rect width="{left}" height="20" fill="{INK}"/><rect x="{left}" width="{right}" height="20" fill="{fill}"/></g>'
        f'<circle cx="11.5" cy="10" r="3.5" fill="{TONES["good"][0] if said["tone"] == "good" else fill}"/>'
        '<g font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11" text-rendering="geometricPrecision">'
        f'<text x="20" y="14" fill="{PAPER}" textLength="{label_w:.0f}" lengthAdjust="spacingAndGlyphs">{html.escape(label)}</text>'
        f'<text x="{left + 7}" y="14" fill="{ink}" textLength="{message_w:.0f}" lengthAdjust="spacingAndGlyphs">{html.escape(message)}</text>'
        "</g></svg>\n"
    )


def endpoint(site: dict) -> dict:
    """The same badge as the JSON a shields.io endpoint badge reads (https://shields.io/badges/endpoint-badge)."""
    said = state(site)
    return {"schemaVersion": 1, "label": said["label"], "message": said["message"], "color": TONES[said["tone"]][0].lstrip("#"), "labelColor": INK.lstrip("#")}
