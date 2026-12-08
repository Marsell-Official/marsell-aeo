"""robots.txt as RFC 9309 defines it: groups, longest match, wildcards, and what an unread file means."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Rule:
    allow: bool
    pattern: str

    @property
    def line(self) -> str:
        return f"{'Allow' if self.allow else 'Disallow'}: {self.pattern}"


@dataclass
class Group:
    agents: List[str] = field(default_factory=list)
    rules: List[Rule] = field(default_factory=list)


@dataclass
class Robots:
    groups: List[Group] = field(default_factory=list)
    sitemaps: List[str] = field(default_factory=list)


@dataclass
class Verdict:
    allowed: bool
    via: str  # "explicit" (the bot's own group), "wildcard" (the * group) or "default" (no rule matched)
    rule: Optional[str] = None  # the line that decided it, e.g. "Disallow: /"
    group: Optional[str] = None  # the User-agent line of the deciding group


_TOKEN = re.compile(r"[A-Za-z0-9_-]+")


def product_token(value: str) -> str:
    """The product token of a User-agent line, lower case: "Googlebot/2.1" and "googlebot" are one crawler."""
    value = value.strip()
    if value == "*":
        return "*"
    match = _TOKEN.match(value)
    return match.group(0).lower() if match else value.lower()


def parse(text: str) -> Robots:
    robots = Robots()
    current: Optional[Group] = None
    open_for_agents = False  # consecutive User-agent lines share one group until a rule appears
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "sitemap":
            if value:
                robots.sitemaps.append(value)
        elif key == "user-agent":
            if current is None or not open_for_agents:
                current = Group()
                robots.groups.append(current)
                open_for_agents = True
            if value:
                current.agents.append(product_token(value))
        elif key in ("allow", "disallow"):
            open_for_agents = False
            if current is None:
                continue  # a rule before any User-agent line belongs to no group
            if value:  # an empty Disallow: forbids nothing (RFC 9309, 2.2.2)
                current.rules.append(Rule(allow=(key == "allow"), pattern=value))
        else:
            # Any other record (Crawl-delay, Host) ends the run of User-agent lines without adding a rule.
            if current is not None and current.agents:
                open_for_agents = False
    return robots


def _regex(pattern: str) -> "re.Pattern[str]":
    anchored = pattern.endswith("$")
    core = pattern[:-1] if anchored else pattern
    return re.compile("^" + ".*".join(re.escape(part) for part in core.split("*")) + ("$" if anchored else ""))


def _rules_for(robots: Robots, bot: str, fallback: Optional[str] = None) -> Tuple[List[Rule], str, Optional[str]]:
    for name in (bot, fallback):
        if not name:
            continue
        token = product_token(name)
        own = [group for group in robots.groups if token in group.agents]
        if own:  # groups naming the same crawler are read as one (RFC 9309, 2.2.1)
            return [rule for group in own for rule in group.rules], "explicit", name
    star = [group for group in robots.groups if "*" in group.agents]
    if star:
        return [rule for group in star for rule in group.rules], "wildcard", "*"
    return [], "default", None


def evaluate(robots: Robots, bot: str, path: str = "/", fallback: Optional[str] = None) -> Verdict:
    """Whether `bot` may fetch `path`. The longest matching rule wins; on a tie, Allow wins.

    `fallback` names the crawler whose group this one follows when it has none of its own
    (Apple: Applebot follows Googlebot's group)."""
    rules, via, group = _rules_for(robots, bot, fallback)
    if not path.startswith("/"):
        path = "/" + path
    best: Optional[Rule] = None
    for rule in rules:
        if not _regex(rule.pattern).search(path):
            continue
        if best is None or len(rule.pattern) > len(best.pattern) or (len(rule.pattern) == len(best.pattern) and rule.allow):
            best = rule
    if best is None:
        return Verdict(allowed=True, via=via, group=group)
    return Verdict(allowed=best.allow, via=via, rule=best.line, group=group)


def addressed(robots: Robots, bot: str) -> bool:
    """Whether the file has a group naming this crawler."""
    token = product_token(bot)
    return any(token in group.agents for group in robots.groups)
