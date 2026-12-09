"""A comment on a pull request that says what the change broke for AI crawlers.

One comment for each pull request, found again by a hidden mark and rewritten on every push, so a pull request
never collects a pile of them. Nothing is posted while there is nothing to say. When the problem it reported is
gone, the same comment says so.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from . import REPO_URL, __version__, changes, net, read_json
from .sitecheck import SEVERITIES

MARK = "<!-- marsell-aeo -->"
DEFAULT_API = "https://api.github.com"
# GitHub refuses a comment longer than this many characters.
COMMENT_CHARS = 65536
# GitHub's largest page of comments.
PAGE = 100


def _problems(site: dict, threshold: str) -> List[dict]:
    limit = SEVERITIES.index(threshold)
    rows = [c for c in site["checks"] if c["status"] == "fail" and SEVERITIES.index(c["severity"]) <= limit]
    return sorted(rows, key=lambda c: SEVERITIES.index(c["severity"]))


def _foot(site: dict, base: Optional[dict]) -> str:
    against = f", compared with {base['home']}" if base else ""
    return f"<sub>Checked {site['home']}{against} with [marsell-aeo]({REPO_URL}) {__version__}. The whole report is on this run's summary page.</sub>"


def _fit(parts: List[str], foot: str) -> str:
    """The comment, within what GitHub takes. A comment too long loses its tail, at a line, and says so."""
    text = "\n".join(parts)
    room = COMMENT_CHARS - len(foot) - 200
    if len(text) > room:
        text = text[:room].rsplit("\n", 1)[0] + "\n\nThe rest did not fit in a comment. It is on this run's summary page."
    return f"{MARK}\n{text}\n\n{foot}\n"


def body(site: dict, base: Optional[dict] = None, threshold: str = "high") -> Optional[str]:
    """The comment for this check, or None when it has nothing to report.

    With a `base` (the live site, checked in the same run) the comment is about what the change did: a crawler
    newly shut out, or a new problem at `threshold` or above. Without one it lists the problems at `threshold`
    or above on the site that was checked, and says it cannot tell which of them the change made.
    """
    if base is not None:
        diff = changes.compare(base, site)
        if not diff["comparable"]:
            return None  # a preview that did not answer is said in the job's own log, not on the pull request
        if not (diff["shutOut"] or changes.broke_at(diff, threshold)):
            return None
        n = len(diff["shutOut"])
        title = f"This change shuts {n} AI {'crawler' if n == 1 else 'crawlers'} out" if n else "This change breaks something AI engines read"
        parts = [f"## {title}", "", f"Compared with {base['home']} as it is live now.", "", changes.markdown(diff, level=2)]
        return _fit(parts, _foot(site, base))
    found = _problems(site, threshold)
    if not found:
        return None
    parts = [
        f"## AI crawl check: {len(found)} {'problem' if len(found) == 1 else 'problems'} at {threshold} or above", "",
        f"This is what {site['home']} serves. Nothing here says which of these this change made: set `base-url` to the live site to see only the difference.", "",
    ]
    for c in found:
        parts += [f"### {c['severity'].upper()}: {c['title']}", "", c["summary"], ""]
        if c["fix"]:
            parts += [f"**The fix.** {c['fix']}", ""]
        if c["snippet"]:
            parts += ["```", c["snippet"], "```", ""]
        if c["source"]:
            parts += [f"Source: {c['source']}", ""]
    return _fit(parts, _foot(site, None))


def resolved(site: dict, base: Optional[dict]) -> str:
    return f"{MARK}\n## AI crawl check: clear\n\nThe problem reported here earlier is gone as of the latest push.\n\n{_foot(site, base)}\n"


# ----------------------------------------------------------------------------- GitHub


class GitHubError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status = status


def _call(method: str, url: str, token: str, payload: Optional[dict] = None, timeout: float = 30.0) -> Any:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": f"marsell-aeo/{__version__}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=net._context()) as response:
            return json.loads(response.read().decode("utf-8", errors="replace") or "null")
    except urllib.error.HTTPError as err:
        said = ""
        try:
            said = json.loads(err.read().decode("utf-8", errors="replace")).get("message") or ""
        except Exception:
            pass
        raise GitHubError(err.code, said or "refused") from None
    except (urllib.error.URLError, OSError) as err:
        raise GitHubError(0, str(getattr(err, "reason", err))) from None


def pull_request(env: Optional[Dict[str, str]] = None) -> Tuple[str, Optional[int]]:
    """(the repository as owner/name, the pull request's number), from what GitHub Actions sets for a run."""
    env = dict(os.environ if env is None else env)
    number = None
    path = env.get("GITHUB_EVENT_PATH")
    if path and os.path.isfile(path):
        try:
            event = read_json(path)
            number = (event.get("pull_request") or {}).get("number") or (event.get("number") if "pull_request" in event else None)
        except (ValueError, OSError):
            number = None
    return env.get("GITHUB_REPOSITORY", ""), int(number) if number else None


def find_comment(api: str, repo: str, number: int, token: str) -> Optional[dict]:
    page = 1
    while True:
        rows = _call("GET", f"{api}/repos/{repo}/issues/{number}/comments?per_page={PAGE}&page={page}", token) or []
        for row in rows:
            if str(row.get("body") or "").startswith(MARK):
                return row
        if len(rows) < PAGE:
            return None
        page += 1


def post(text: Optional[str], cleared: str, repo: str, number: int, token: str, api: str = DEFAULT_API) -> str:
    """Write, rewrite or clear this pull request's comment. Returns what was done, in words.

    `text` is the comment to show, or None when there is nothing to report; then an earlier comment is rewritten
    to `cleared`, and with no earlier comment nothing is posted.
    """
    api = api.rstrip("/")
    earlier = find_comment(api, repo, number, token)
    if text is None and earlier is None:
        return "Nothing to report, so no comment was posted."
    if earlier is not None:
        new = text if text is not None else cleared
        if str(earlier.get("body") or "").strip() == new.strip():
            return "The comment already says this."
        _call("PATCH", f"{api}/repos/{repo}/issues/comments/{earlier['id']}", token, {"body": new})
        return "The comment on the pull request was updated." if text is not None else "The earlier comment now says the problem is gone."
    _call("POST", f"{api}/repos/{repo}/issues/{number}/comments", token, {"body": text})
    return "A comment was posted on the pull request."
