# Changelog

## 0.1.2 (2026-12-19)

- Much faster on large repositories: checking Home Assistant (2,366 rules, about 32,000
  files) went from 15 seconds to under half a second, with identical results.

## 0.1.1 (2026-12-19)

- Added a [pre-commit](https://pre-commit.com) hook.

## 0.1.0 (2026-12-19)

First release.

- 13 checks for mistakes that GitHub silently ignores in `CODEOWNERS` files.
- GitHub Action with annotations on the exact line of the problem.
- Command-line tool with text, JSON and GitHub output, and `--who-owns` to see who owns a file.
