import json
import subprocess

from codeowners_doctor.checks import check_files, check_owners, find_codeowners, owners_for
from codeowners_doctor.cli import main
from codeowners_doctor.parser import owner_kind, parse


def codes(problems):
    return [problem.code for problem in problems]


# ---------------------------------------------------------------- parser


def test_valid_file_has_no_problems():
    result = parse("# comment\n\n* @org/core\n/docs/ @alice user@example.com  # trailing comment\n")
    assert result.problems == []
    assert [(r.pattern, r.owners) for r in result.rules] == [
        ("*", ["@org/core"]),
        ("/docs/", ["@alice", "user@example.com"]),
    ]


def test_section_headers_are_errors_and_not_rules():
    result = parse("[Docs]\ndocs/ @a\n^[Optional][2] @b\n")
    assert codes(result.problems) == ["CO101", "CO101"]
    assert [r.pattern for r in result.rules] == ["docs/"]


def test_unsupported_gitignore_syntax():
    result = parse("!secret.txt @a\n*.[ch] @b\n\\#file @c\n")
    assert codes(result.problems) == ["CO102", "CO103", "CO104"]
    assert result.rules == []


def test_invalid_owners():
    result = parse("*.py alice @-bad @org/ @ok\n")
    assert codes(result.problems) == ["CO105"]
    assert "'alice'" in result.problems[0].message
    assert "'@ok'" not in result.problems[0].message
    assert result.rules == []


def test_rule_without_owners_is_kept_with_a_warning():
    result = parse("* @a\n/generated/\n")
    assert codes(result.problems) == ["CO106"]
    assert result.rules[1].owners == []


def test_duplicate_pattern_points_at_the_earlier_line():
    result = parse("*.js @a\n*.py @b\n*.js @c\n")
    assert codes(result.problems) == ["CO107"]
    assert result.problems[0].line == 1


def test_owner_kind():
    assert owner_kind("@alice") == "user"
    assert owner_kind("@my-org/web-team") == "team"
    assert owner_kind("dev@example.com") == "email"
    assert owner_kind("alice") is None
    assert owner_kind("@-alice") is None
    assert owner_kind("@old-name-") == "user"  # older accounts can end with "-"
    assert owner_kind("@") is None


# ---------------------------------------------------------------- files

FILES = ["README.md", "src/app.py", "src/util.py", "docs/guide.md", "Makefile"]


def test_last_match_wins():
    rules = parse("* @all\nsrc/ @dev\n/src/util.py @util\n").rules
    assert owners_for("src/util.py", rules)[1] == ["@util"]
    assert owners_for("src/app.py", rules)[1] == ["@dev"]
    assert owners_for("README.md", rules)[1] == ["@all"]


def test_pattern_matching_nothing():
    rules = parse("* @all\n/lib/ @nobody\n").rules
    problems = check_files(rules, FILES)
    assert codes(problems) == ["CO201"]
    assert problems[0].line == 2


def test_shadowed_rule():
    rules = parse("src/ @dev\n* @all\n").rules
    problems = check_files(rules, FILES)
    assert codes(problems) == ["CO202"]
    assert problems[0].line == 1


def test_coverage_is_a_note_by_default_and_an_error_when_required():
    rules = parse("src/ @dev\n").rules
    note = check_files(rules, FILES)
    assert codes(note) == ["CO203"]
    assert note[0].severity == "info"
    assert "3 of 5 files" in note[0].message
    error = check_files(rules, FILES, require_coverage=True)
    assert error[0].severity == "error"


def test_ownerless_rule_counts_as_unowned():
    rules = parse("* @all\n/docs/\n").rules
    problems = check_files(rules, FILES, require_coverage=True)
    assert codes(problems) == ["CO203"]
    assert "docs/guide.md" in problems[0].message


def test_find_codeowners_prefers_github_folder(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "CODEOWNERS").write_text("* @a\n")
    (tmp_path / "CODEOWNERS").write_text("* @b\n")
    path, problems = find_codeowners(tmp_path)
    assert path == tmp_path / ".github" / "CODEOWNERS"
    assert codes(problems) == ["CO002"]


# ---------------------------------------------------------------- owners API


def fake_fetch(responses):
    calls = []

    def fetch(path, accept="application/vnd.github+json"):
        calls.append(path)
        return responses.get(path, (404, {}))

    fetch.calls = calls
    return fetch


def test_check_owners():
    repo = "acme/web"
    fetch = fake_fetch(
        {
            "/repos/acme/web/collaborators/alice/permission": (
                200,
                {"permission": "write", "user": {"permissions": {"push": True}}},
            ),
            "/repos/acme/web/collaborators/reader/permission": (
                200,
                {"permission": "read", "user": {"permissions": {"push": False}}},
            ),
            "/orgs/acme/teams/core/repos/acme/web": (200, {"permissions": {"push": True}}),
            "/repos/acme/web/collaborators/flaky/permission": (500, {}),
        }
    )
    rules = parse(
        "* @alice @acme/core\n/docs/ @reader @ghost\n/x/ @acme/missing dev@acme.com @alice\n"
        "/y/ @flaky\n"
    ).rules
    problems = check_owners(rules, repo, fetch)
    found = [(p.line, p.severity, p.message.split(" ")[0]) for p in problems]
    assert found == [
        (2, "error", "@reader"),
        (2, "error", "@ghost"),
        (3, "error", "@acme/missing"),
        (4, "warning", "@flaky"),
    ]
    # Each owner is looked up once, and emails are not looked up.
    assert fetch.calls.count("/repos/acme/web/collaborators/alice/permission") == 1
    assert not any("dev@acme.com" in call for call in fetch.calls)


# ---------------------------------------------------------------- CLI


def make_repo(tmp_path, codeowners):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "CODEOWNERS").write_text(codeowners)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('hi')\n")
    (tmp_path / "README.md").write_text("# demo\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    return tmp_path


def test_cli_clean_repo_exits_zero(tmp_path, capsys):
    repo = make_repo(tmp_path, "* @team\n/src/ @dev\n")
    assert main([str(repo)]) == 0
    assert "no problems found" in capsys.readouterr().out


def test_cli_reports_errors_and_exit_code(tmp_path, capsys):
    repo = make_repo(tmp_path, "[Backend]\n* @team\n/lib/ @dev\n")
    assert main([str(repo)]) == 1
    out = capsys.readouterr().out
    assert ".github/CODEOWNERS:1: ERROR [CO101]" in out
    assert ".github/CODEOWNERS:3: WARNING [CO201]" in out


def test_cli_warnings_only_fail_with_strict(tmp_path):
    repo = make_repo(tmp_path, "* @team\n/lib/ @dev\n")
    assert main([str(repo)]) == 0
    assert main([str(repo), "--strict"]) == 1


def test_cli_github_annotations(tmp_path, capsys):
    repo = make_repo(tmp_path, "* @team\n!x @a\n")
    main([str(repo), "--format", "github"])
    out = capsys.readouterr().out
    assert "::error file=.github/CODEOWNERS,line=2,title=CO102::" in out


def test_cli_json(tmp_path, capsys):
    repo = make_repo(tmp_path, "* @team\n/lib/ @dev\n")
    main([str(repo), "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["file"] == ".github/CODEOWNERS"
    assert data["problems"][0]["code"] == "CO201"


def test_cli_who_owns(tmp_path, capsys):
    repo = make_repo(tmp_path, "* @team\n/src/ @dev\n")
    assert main([str(repo), "--who-owns", "src/app.py", "--who-owns", "README.md"]) == 0
    out = capsys.readouterr().out
    assert "src/app.py: @dev (line 2 '/src/')" in out
    assert "README.md: @team (line 1 '*')" in out


def test_cli_missing_file(tmp_path, capsys):
    assert main([str(tmp_path)]) == 2
    assert "no CODEOWNERS file found" in capsys.readouterr().err


def test_cli_check_owners_needs_token(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    repo = make_repo(tmp_path, "* @team\n")
    assert main([str(repo), "--check-owners", "--repo", "a/b"]) == 2


def test_fast_matching_agrees_with_simple_matching():
    import random

    from codeowners_doctor.checks import _match_all
    from codeowners_doctor.matcher import matches

    rng = random.Random(1234)
    parts = ["src", "docs", "api", "a.py", "b.md", "logs", "x"]
    files = sorted(
        {"/".join(rng.choice(parts) for _ in range(rng.randint(1, 4))) for _ in range(300)}
    )
    pieces = parts + ["*", "**", "*.py", "?.md"]
    patterns = []
    for _ in range(200):
        body = "/".join(rng.choice(pieces) for _ in range(rng.randint(1, 3)))
        patterns.append(rng.choice(["", "/"]) + body + rng.choice(["", "/"]))
    rules = parse("\n".join(f"{p} @team" for p in patterns)).rules

    hits, winner = _match_all(rules, files)
    for rule in rules:
        assert hits[rule.line] == sum(matches(rule.pattern, f) for f in files), rule.pattern
    for path in files:
        expected = None
        for rule in rules:
            if matches(rule.pattern, path):
                expected = rule
        assert winner.get(path) is expected, path
