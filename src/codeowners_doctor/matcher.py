"""Turn CODEOWNERS patterns into regular expressions.

GitHub says CODEOWNERS patterns follow "most" gitignore rules. The rules used here:

* Paths are case sensitive.
* A pattern that starts with ``/`` or has a ``/`` before its last character is
  anchored to the repository root. Otherwise it can match at any depth.
* A pattern that ends with ``/`` matches a directory and everything inside it.
* ``*`` matches anything except ``/``. ``?`` matches one character except ``/``.
* ``**`` matches across directories (``**/x``, ``a/**/b``, ``a/**``).
* A pattern that matches a directory also matches everything inside it, except
  when the last part of the pattern is a lone ``*`` (``docs/*`` only matches
  files directly inside ``docs``).
"""

from __future__ import annotations

import re
from functools import lru_cache


def _translate_segment(segment: str) -> str:
    out = []
    for char in segment:
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(char))
    return "".join(out)


@lru_cache(maxsize=4096)
def compile_pattern(pattern: str) -> re.Pattern[str]:
    """Compile one CODEOWNERS pattern into a regex that matches whole paths."""
    pat = pattern.strip()
    if pat in ("*", "**", "/**"):
        return re.compile(r".+")

    dir_only = pat.endswith("/")
    pat = pat.rstrip("/")
    anchored = pat.startswith("/") or "/" in pat
    pat = pat.lstrip("/")

    segments = pat.split("/")
    parts: list[str] = []
    for index, segment in enumerate(segments):
        is_last = index == len(segments) - 1
        if segment == "**":
            if index == 0:
                parts.append("(?:.*/)?")
            elif is_last:
                parts.append(".*")
            else:
                parts.append("(?:.*/)?")
            continue
        parts.append(_translate_segment(segment))
        if not is_last:
            parts.append("/")

    body = "".join(parts)
    prefix = "" if anchored else "(?:.*/)?"

    last = segments[-1]
    if dir_only:
        suffix = "/.*"
    elif last == "**":
        suffix = ""
    elif last == "*":
        suffix = ""
    else:
        suffix = "(?:/.*)?"
    return re.compile(prefix + body + suffix)


def literal_prefix(pattern: str) -> str:
    """Return text that every path matched by an anchored ``pattern`` must start with.

    Floating patterns (like ``*.js``) can match anywhere, so they return "".
    """
    pat = pattern.strip()
    if pat in ("*", "**", "/**"):
        return ""
    body = pat.rstrip("/")
    if not (body.startswith("/") or "/" in body):
        return ""
    prefix = []
    for char in body.lstrip("/"):
        if char in "*?":
            break
        prefix.append(char)
    return "".join(prefix)


def normalize(path: str) -> str:
    return path.replace("\\", "/").lstrip("/")


def matches(pattern: str, path: str) -> bool:
    """Return True if ``pattern`` matches the repository-relative ``path``."""
    return compile_pattern(pattern).fullmatch(normalize(path)) is not None
