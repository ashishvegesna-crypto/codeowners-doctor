import pytest

from codeowners_doctor.matcher import matches

# Examples taken from GitHub's "About code owners" documentation.
CASES = [
    ("*", "README.md", True),
    ("*", "src/deep/file.py", True),
    ("/*", "README.md", True),
    ("/*", "src/app.py", False),  # only files in the root folder
    ("*.js", "app.js", True),
    ("*.js", "src/app.js", True),
    ("*.js", "app.jsx", False),
    ("*.go", "main.go", True),
    ("/build/logs/", "build/logs/a.log", True),
    ("/build/logs/", "build/logs/deep/b.log", True),
    ("/build/logs/", "src/build/logs/a.log", False),
    ("docs/*", "docs/getting-started.md", True),
    ("docs/*", "docs/build-app/troubleshooting.md", False),
    ("docs/*", "src/docs/readme.md", False),
    ("apps/", "apps/main.py", True),
    ("apps/", "src/apps/main.py", True),
    ("apps/", "apps", False),
    ("/docs/", "docs/a/b/c.md", True),
    ("/docs/", "src/docs/a.md", False),
    ("/scripts/", "scripts/run.sh", True),
    ("**/logs", "logs/a.log", True),
    ("**/logs", "build/logs/a.log", True),
    ("**/logs", "deeply/nested/logs/x", True),
    ("**/logs", "logs", True),
    ("/apps/github", "apps/github", True),
    ("/apps/github", "apps/github/x.py", True),
    ("/apps/github", "src/apps/github", False),
    ("/apps/github", "apps/github-old/x.py", False),
    ("a/**/b", "a/b", True),
    ("a/**/b", "a/x/y/b", True),
    ("a/**/b", "x/a/b", False),
    ("src/**", "src/a/b.py", True),
    ("src/**", "src", False),
    ("Makefile", "Makefile", True),
    ("Makefile", "tools/Makefile", True),
    ("README.md", "readme.md", False),  # case sensitive
    ("file?.txt", "file1.txt", True),
    ("file?.txt", "file10.txt", False),
    ("*.md", "docs/guide.md", True),
    ("/*.md", "README.md", True),
    ("/*.md", "docs/guide.md", False),
    ("a.b", "aXb", False),  # dots are literal
]


@pytest.mark.parametrize(("pattern", "path", "expected"), CASES)
def test_matches(pattern, path, expected):
    assert matches(pattern, path) is expected


def test_leading_slash_and_backslashes_in_path_are_normalized():
    assert matches("/src/", "/src/a.py")
    assert matches("/src/", "src\\a.py")
