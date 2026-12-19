# CODEOWNERS Doctor

[![CI](https://github.com/ashishvegesna-crypto/codeowners-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/ashishvegesna-crypto/codeowners-doctor/actions/workflows/ci.yml)
[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-db61a2?logo=githubsponsors)](https://github.com/sponsors/ashishvegesna-crypto)

**Find mistakes in your GitHub `CODEOWNERS` file before they silently stop review requests.**

GitHub doesn't tell you when your `CODEOWNERS` file is broken. A line with a typo is simply
skipped, an owner without write access is simply ignored, and a rule placed in the wrong order
never applies. Your pull requests keep merging without the reviews you thought you required.

`codeowners-doctor` reads your `CODEOWNERS` file the way GitHub does and tells you exactly which
lines are wrong and why. It has no dependencies, runs anywhere Python 3.9+ runs, and ships as a
GitHub Action.

```text
$ codeowners-doctor
.github/CODEOWNERS:3: ERROR [CO101] '[Backend]' is a GitLab section header. GitHub does not support sections, so it skips this line.
.github/CODEOWNERS:5: WARNING [CO202] '/kinds/dashboard' never takes effect: every file it matches is also matched by a later line, and the last match wins. Move it lower or remove it.
.github/CODEOWNERS:7: WARNING [CO201] '/src/panel/Styles*.tsx/' does not match any file in the repository. Check for typos, wrong case, or files that were moved or deleted.

1 error(s), 2 warning(s), 0 note(s)
```

On its first test run against real projects in December 2026, it found a rule in
[Grafana](https://github.com/grafana/grafana)'s `CODEOWNERS` that can never apply (a later
`/kinds/` line overrides `/kinds/dashboard`) and a rule that matches nothing because of a stray
trailing `/`.

## Use it as a GitHub Action

Add `.github/workflows/codeowners.yml`:

```yaml
name: CODEOWNERS
on:
  pull_request:
    paths: [".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"]
  push:
    branches: [main]

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: ashishvegesna-crypto/codeowners-doctor@v0.1.2
```

Problems show up as annotations on the exact line of your `CODEOWNERS` file in the pull request.

| Input | Default | What it does |
| --- | --- | --- |
| `path` | `.` | Repository folder to check |
| `strict` | `false` | Fail on warnings, not just errors |
| `require-coverage` | `false` | Fail if any file has no code owner |
| `check-owners` | `false` | Check through the GitHub API that every owner exists and has write access |
| `token` | `${{ github.token }}` | Token for `check-owners`. Checking teams needs a token with `read:org` |

## Use it from the command line

```bash
pip install git+https://github.com/ashishvegesna-crypto/codeowners-doctor
cd your-repo
codeowners-doctor
```

| Option | What it does |
| --- | --- |
| `ROOT` | Repository folder (default: current folder) |
| `-f, --file FILE` | Check this file instead of the one GitHub would pick |
| `--format text\|json\|github` | Output format (`github` prints Actions annotations) |
| `--strict` | Exit with an error on warnings too |
| `--require-coverage` | Treat files without a code owner as an error |
| `--no-files` | Only check the file's syntax, not which files it matches |
| `--check-owners --repo OWNER/NAME` | Check owners through the GitHub API (needs `GITHUB_TOKEN`) |
| `--who-owns PATH` | Print who owns a file, and which line decides it |

```text
$ codeowners-doctor --who-owns src/api/routes.py
src/api/routes.py: @org/backend (line 4 '/src/api/')
```

Exit codes: `0` no errors, `1` problems found, `2` the tool could not run (for example, no
`CODEOWNERS` file).

## Use it with pre-commit

Add this to `.pre-commit-config.yaml` to check `CODEOWNERS` before every commit that changes it:

```yaml
repos:
  - repo: https://github.com/ashishvegesna-crypto/codeowners-doctor
    rev: v0.1.2
    hooks:
      - id: codeowners-doctor
```

## What it checks

| Code | Level | Problem |
| --- | --- | --- |
| CO001 | error | File is 3 MB or larger, so GitHub ignores all of it |
| CO002 | warning | More than one `CODEOWNERS` file; only the first of `.github/`, root, `docs/` is used |
| CO101 | error | GitLab-style section header like `[Docs]`, which GitHub skips |
| CO102 | error | `!` negation, which GitHub does not support |
| CO103 | error | `[ ]` character ranges, which GitHub does not support |
| CO104 | error | `\` escapes, which GitHub does not support |
| CO105 | error | Owner that isn't `@user`, `@org/team` or an email, so GitHub skips the whole line |
| CO106 | warning | Pattern with no owners, which removes ownership set by earlier lines |
| CO107 | warning | Same pattern on more than one line; only the last one counts |
| CO201 | warning | Pattern that matches no file in the repository |
| CO202 | warning | Rule that never takes effect because later lines match all of its files |
| CO203 | note (error with `--require-coverage`) | Files with no code owner |
| CO301 | error | Owner that doesn't exist or lacks write access (with `--check-owners`) |

These rules follow GitHub's
[About code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)
documentation: patterns use gitignore-style matching, paths are case sensitive, and the last
matching line decides who owns a file.

## How patterns are matched

* A pattern starting with `/`, or with a `/` in the middle, is anchored to the repository root.
  Other patterns (`*.js`, `Makefile`, `apps/`) match at any depth.
* A pattern ending with `/` matches that folder and everything inside it.
* `*` matches anything except `/`, `?` matches one character, and `**` matches across folders.
* `docs/*` matches files directly inside `docs/`, but not files in its subfolders.

If you find a pattern that GitHub matches differently, please
[open an issue](https://github.com/ashishvegesna-crypto/codeowners-doctor/issues) with the
pattern and the path.

## Contributing

```bash
git clone https://github.com/ashishvegesna-crypto/codeowners-doctor
cd codeowners-doctor
pip install -e . pytest ruff
pytest
ruff check . && ruff format --check .
```

Bug reports, false positives and ideas for new checks are all welcome.

## Support this project

I'm a first-year computer science student, and I put a lot of time into making this tool
reliable. If it saves you or your team from a missed review, I'm open to
[sponsorships](https://github.com/sponsors/ashishvegesna-crypto). Even a small amount makes a
real difference for me. It's completely optional, and a star or a bug report helps too.
Thank you!

I built this with help from Claude, an AI assistant. Every check is covered by tests, and I
review every change.

## License

[MIT](LICENSE)
