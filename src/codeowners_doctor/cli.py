"""Command-line interface: ``codeowners-doctor [options] [ROOT]``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .checks import (
    check_files,
    check_owners,
    check_size,
    find_codeowners,
    github_fetch,
    list_repo_files,
    owners_for,
)
from .parser import Problem, parse

_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
_COLORS = {"error": "\033[31m", "warning": "\033[33m", "info": "\033[36m"}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codeowners-doctor",
        description="Find mistakes in a GitHub CODEOWNERS file before they silently "
        "stop reviews from being requested.",
    )
    parser.add_argument(
        "root", nargs="?", default=".", help="repository folder (default: current folder)"
    )
    parser.add_argument(
        "-f", "--file", help="CODEOWNERS file to check (default: the one GitHub would use)"
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "github"),
        default="text",
        help="output format; 'github' prints annotations for GitHub Actions",
    )
    parser.add_argument("--strict", action="store_true", help="exit with an error on warnings too")
    parser.add_argument(
        "--require-coverage",
        action="store_true",
        help="treat files without any code owner as an error",
    )
    parser.add_argument(
        "--no-files",
        action="store_true",
        help="skip checks that look at the repository's files",
    )
    parser.add_argument(
        "--check-owners",
        action="store_true",
        help="use the GitHub API to check that owners exist and have write access "
        "(needs --repo and a GITHUB_TOKEN environment variable)",
    )
    parser.add_argument("--repo", help="OWNER/NAME of the repository, for --check-owners")
    parser.add_argument(
        "--who-owns",
        metavar="PATH",
        action="append",
        help="print the owners of PATH instead of checking (can be repeated)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _print_text(problems: list[Problem], file_label: str) -> None:
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    for problem in problems:
        where = f"{file_label}:{problem.line}" if problem.line else file_label
        label = problem.severity.upper()
        if color:
            label = f"{_COLORS[problem.severity]}{label}\033[0m"
        print(f"{where}: {label} [{problem.code}] {problem.message}")
    counts = {s: sum(p.severity == s for p in problems) for s in _SEVERITY_ORDER}
    if not problems:
        print(f"{file_label}: no problems found")
    else:
        print(
            f"\n{counts['error']} error(s), {counts['warning']} warning(s), "
            f"{counts['info']} note(s)"
        )


def _escape_annotation(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _print_github(problems: list[Problem], file_label: str) -> None:
    command = {"error": "error", "warning": "warning", "info": "notice"}
    for problem in problems:
        location = f"file={file_label}"
        if problem.line:
            location += f",line={problem.line}"
        print(
            f"::{command[problem.severity]} {location},title={problem.code}::"
            f"{_escape_annotation(problem.message)}"
        )
    _print_text(problems, file_label)


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = Path(args.root).resolve()

    problems: list[Problem] = []
    if args.file:
        path = Path(args.file)
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        if not path.is_file():
            print(f"codeowners-doctor: {args.file} not found", file=sys.stderr)
            return 2
    else:
        path, location_problems = find_codeowners(root)
        problems.extend(location_problems)
        if path is None:
            print(
                "codeowners-doctor: no CODEOWNERS file found in .github/, the root folder or docs/",
                file=sys.stderr,
            )
            return 2

    try:
        file_label = path.relative_to(root).as_posix()
    except ValueError:
        file_label = str(path)

    problems.extend(check_size(path))
    result = parse(path.read_text(encoding="utf-8", errors="replace"))

    if args.who_owns:
        for target in args.who_owns:
            rule, owners = owners_for(target, result.rules)
            if rule is None:
                print(f"{target}: no owner")
            elif not owners:
                print(f"{target}: no owner (line {rule.line} '{rule.pattern}' removes it)")
            else:
                print(f"{target}: {' '.join(owners)} (line {rule.line} '{rule.pattern}')")
        return 0

    problems.extend(result.problems)
    if not args.no_files:
        problems.extend(
            check_files(result.rules, list_repo_files(root), require_coverage=args.require_coverage)
        )
    if args.check_owners:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        repo = args.repo or os.environ.get("GITHUB_REPOSITORY")
        if not token or not repo:
            print(
                "codeowners-doctor: --check-owners needs --repo OWNER/NAME and a "
                "GITHUB_TOKEN environment variable",
                file=sys.stderr,
            )
            return 2
        api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")
        problems.extend(check_owners(result.rules, repo, github_fetch(token, api_url)))

    problems.sort(key=lambda p: (p.line or 0, _SEVERITY_ORDER[p.severity], p.code))

    if args.format == "json":
        print(
            json.dumps(
                {
                    "file": file_label,
                    "problems": [problem.__dict__ for problem in problems],
                },
                indent=2,
            )
        )
    elif args.format == "github":
        _print_github(problems, file_label)
    else:
        _print_text(problems, file_label)

    failing = {"error", "warning"} if args.strict else {"error"}
    return 1 if any(p.severity in failing for p in problems) else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
