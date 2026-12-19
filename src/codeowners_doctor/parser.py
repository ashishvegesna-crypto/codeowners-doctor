"""Read a CODEOWNERS file into rules, and report lines GitHub would not understand."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# @user, @org/team, or an email address. New GitHub usernames cannot end with "-" or
# contain "--", but some older accounts do, so only the first character is strict.
_USER_RE = re.compile(r"^@[A-Za-z0-9][A-Za-z0-9-]{0,38}$")
_TEAM_RE = re.compile(r"^@[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]+$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# GitLab-style section header: [Name], ^[Name], [Name][2], optionally followed by owners.
_SECTION_RE = re.compile(r"^\^?\[[^\]]*\](?:\[\d+\])?(?:\s|$)")


@dataclass
class Rule:
    line: int
    pattern: str
    owners: list[str]


@dataclass
class Problem:
    code: str
    severity: str  # "error" | "warning" | "info"
    message: str
    line: int | None = None
    path: str | None = None


@dataclass
class ParseResult:
    rules: list[Rule] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)


def owner_kind(owner: str) -> str | None:
    """Return "user", "team" or "email" for a valid owner, otherwise None."""
    if _TEAM_RE.match(owner):
        return "team"
    if _USER_RE.match(owner):
        return "user"
    if not owner.startswith("@") and _EMAIL_RE.match(owner):
        return "email"
    return None


def _strip_comment(raw: str) -> str:
    # GitHub treats "#" as the start of a comment. It does not support "\#" escapes.
    index = raw.find("#")
    if index == -1:
        return raw
    if index > 0 and raw[index - 1] == "\\":
        return raw  # keep it, so the escape check below can report it
    return raw[:index]


def parse(text: str) -> ParseResult:
    result = ParseResult()
    for number, raw in enumerate(text.splitlines(), start=1):
        line = _strip_comment(raw).strip()
        if not line:
            continue

        if _SECTION_RE.match(line):
            result.problems.append(
                Problem(
                    "CO101",
                    "error",
                    f"'{line.split()[0]}' is a GitLab section header. GitHub does not "
                    "support sections, so it skips this line.",
                    number,
                )
            )
            continue

        parts = line.split()
        pattern, owners = parts[0], parts[1:]

        if pattern.startswith("!"):
            result.problems.append(
                Problem(
                    "CO102",
                    "error",
                    f"'{pattern}' uses '!' to negate a pattern. GitHub does not support "
                    "negation, so this line is skipped.",
                    number,
                )
            )
            continue
        if "[" in pattern or "]" in pattern:
            result.problems.append(
                Problem(
                    "CO103",
                    "error",
                    f"'{pattern}' uses a [ ] character range. GitHub does not support "
                    "character ranges, so this line is skipped.",
                    number,
                )
            )
            continue
        if "\\" in pattern:
            result.problems.append(
                Problem(
                    "CO104",
                    "error",
                    f"'{pattern}' uses a backslash escape. GitHub does not support "
                    "escaping in patterns, so this line is skipped.",
                    number,
                )
            )
            continue

        bad = [owner for owner in owners if owner_kind(owner) is None]
        if bad:
            result.problems.append(
                Problem(
                    "CO105",
                    "error",
                    "Invalid owner "
                    + ", ".join(f"'{owner}'" for owner in bad)
                    + ". Owners must look like @username, @org/team-name or an email "
                    "address. GitHub skips a line with invalid syntax.",
                    number,
                )
            )
            continue

        if not owners:
            result.problems.append(
                Problem(
                    "CO106",
                    "warning",
                    f"'{pattern}' has no owners. That is allowed, but it removes "
                    "ownership from every file it matches, including owners set by "
                    "earlier lines. Make sure that is what you want.",
                    number,
                )
            )

        result.rules.append(Rule(number, pattern, owners))

    seen: dict[str, int] = {}
    for rule in result.rules:
        if rule.pattern in seen:
            result.problems.append(
                Problem(
                    "CO107",
                    "warning",
                    f"'{rule.pattern}' is also on line {seen[rule.pattern]}. Only the last "
                    "matching line counts, so the earlier line has no effect. Put all "
                    "owners on one line.",
                    seen[rule.pattern],
                )
            )
        seen[rule.pattern] = rule.line
    return result
