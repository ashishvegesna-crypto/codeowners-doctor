"""Checks that need the repository's files or the GitHub API."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from bisect import bisect_left
from collections.abc import Callable, Iterable
from pathlib import Path

from .matcher import compile_pattern, literal_prefix, matches, normalize
from .parser import Problem, Rule, owner_kind

LOCATIONS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
MAX_SIZE = 3 * 1024 * 1024  # GitHub ignores CODEOWNERS files of 3 MB or more.


def find_codeowners(root: Path) -> tuple[Path | None, list[Problem]]:
    """Find the CODEOWNERS file GitHub would use, in GitHub's lookup order."""
    found = [root / location for location in LOCATIONS if (root / location).is_file()]
    problems: list[Problem] = []
    if len(found) > 1:
        used = found[0].relative_to(root).as_posix()
        ignored = ", ".join(p.relative_to(root).as_posix() for p in found[1:])
        problems.append(
            Problem(
                "CO002",
                "warning",
                f"Found more than one CODEOWNERS file. GitHub only uses {used} and "
                f"ignores {ignored}. Delete the extra files to avoid confusion.",
            )
        )
    return (found[0] if found else None), problems


def check_size(path: Path) -> list[Problem]:
    if path.stat().st_size >= MAX_SIZE:
        return [
            Problem(
                "CO001",
                "error",
                "This CODEOWNERS file is 3 MB or larger. GitHub does not load it at all, "
                "so no reviewers are requested.",
            )
        ]
    return []


def list_repo_files(root: Path) -> list[str]:
    """List tracked files with git, or walk the folder if it is not a git repository."""
    try:
        output = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            check=True,
            capture_output=True,
        ).stdout
        files = [f for f in output.decode("utf-8", "replace").split("\0") if f]
        if files:
            return files
    except (OSError, subprocess.CalledProcessError):
        pass
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            files.append((Path(dirpath) / name).relative_to(root).as_posix())
    return sorted(files)


def owners_for(path: str, rules: list[Rule]) -> tuple[Rule | None, list[str]]:
    """Return the rule that decides ownership of ``path`` (the last match wins)."""
    winner = None
    for rule in rules:
        if matches(rule.pattern, path):
            winner = rule
    return winner, (winner.owners if winner else [])


def _match_all(rules: list[Rule], files: list[str]) -> tuple[dict[int, int], dict[str, Rule]]:
    """Match every rule against every file, quickly.

    Returns how many files each rule matches (by line number) and, for each file, the
    rule that decides its owners. Anchored patterns like ``/src/api/`` only look at
    files that start with their fixed text, found with a binary search over the sorted
    paths, so large repositories stay fast.
    """
    paths = sorted({normalize(f) for f in files})
    hits: dict[int, int] = {}
    winner: dict[str, Rule] = {}
    for rule in rules:
        regex = compile_pattern(rule.pattern)
        prefix = literal_prefix(rule.pattern)
        start = bisect_left(paths, prefix) if prefix else 0
        count = 0
        for index in range(start, len(paths)):
            path = paths[index]
            if prefix and not path.startswith(prefix):
                break
            if regex.fullmatch(path):
                count += 1
                winner[path] = rule
        hits[rule.line] = count
    return hits, winner


def check_files(
    rules: list[Rule], files: Iterable[str], *, require_coverage: bool = False
) -> list[Problem]:
    files = [normalize(f) for f in files]
    hits, winner = _match_all(rules, files)
    deciding: dict[int, int] = {rule.line: 0 for rule in rules}
    for rule in winner.values():
        deciding[rule.line] += 1
    unowned = [path for path in files if path not in winner or not winner[path].owners]

    problems: list[Problem] = []
    for rule in rules:
        if not hits[rule.line]:
            problems.append(
                Problem(
                    "CO201",
                    "warning",
                    f"'{rule.pattern}' does not match any file in the repository. "
                    "Check for typos, wrong case, or files that were moved or deleted.",
                    rule.line,
                )
            )
        elif deciding[rule.line] == 0:
            problems.append(
                Problem(
                    "CO202",
                    "warning",
                    f"'{rule.pattern}' never takes effect: every file it matches is also "
                    "matched by a later line, and the last match wins. Move it lower or "
                    "remove it.",
                    rule.line,
                )
            )

    if unowned:
        sample = ", ".join(unowned[:5]) + (" ..." if len(unowned) > 5 else "")
        problems.append(
            Problem(
                "CO203",
                "error" if require_coverage else "info",
                f"{len(unowned)} of {len(files)} files have no code owner: {sample}",
            )
        )
    return problems


# ---------------------------------------------------------------------------
# Owner checks through the GitHub API

Fetch = Callable[..., tuple[int, dict]]


def github_fetch(token: str, api_url: str = "https://api.github.com") -> Fetch:
    def fetch(path: str, accept: str = "application/vnd.github+json") -> tuple[int, dict]:
        request = urllib.request.Request(
            api_url.rstrip("/") + path,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": accept,
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "codeowners-doctor",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, {}

    return fetch


def check_owners(rules: list[Rule], repo: str, fetch: Fetch) -> list[Problem]:
    """Check that every @user and @org/team exists and has write access to ``repo``."""
    problems: list[Problem] = []
    cache: dict[str, str | None] = {}

    def verdict(owner: str) -> str | None:
        if owner in cache:
            return cache[owner]
        kind = owner_kind(owner)
        reason: str | None = None
        if kind == "user":
            name = owner[1:]
            status, body = fetch(f"/repos/{repo}/collaborators/{name}/permission")
            if status == 404:
                reason = "is not a user with access to this repository"
            elif status == 200:
                perms = body.get("user", {}).get("permissions") or {}
                level = body.get("permission")
                if not (perms.get("push") or level in ("admin", "maintain", "write")):
                    reason = "does not have write access to this repository"
            else:
                reason = f"could not be checked (GitHub API returned {status})"
        elif kind == "team":
            org, slug = owner[1:].split("/", 1)
            status, body = fetch(
                f"/orgs/{org}/teams/{slug}/repos/{repo}",
                accept="application/vnd.github.v3.repository+json",
            )
            if status == 404:
                reason = (
                    "is not a visible team with access to this repository "
                    "(or the token cannot see the team)"
                )
            elif status == 200:
                if not (body.get("permissions") or {}).get("push"):
                    reason = "does not have write access to this repository"
            elif status != 204:
                reason = f"could not be checked (GitHub API returned {status})"
        cache[owner] = reason
        return reason

    for rule in rules:
        for owner in rule.owners:
            reason = verdict(owner)
            if reason:
                severity = "warning" if reason.startswith("could not") else "error"
                problems.append(
                    Problem(
                        "CO301",
                        severity,
                        f"{owner} {reason}. GitHub will not request a review from them.",
                        rule.line,
                    )
                )
    return problems
