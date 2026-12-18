"""Fail when a published page points at a retired origin.

Why this exists: the CEO reported a header icon that led to an old github.io URL
and returned 404 (agentic-architect #21). link_check.py resolves the links a
page carries, but nothing read the canonical or og:url metadata a crawler and a
search engine trust, so an origin that rotted went unnoticed until someone read
the dev.to API by hand. This guard reads the tree instead of the network, so a
dead origin fails here even when nobody follows the link.

Rules enforced, each of which has shipped broken before:
1. No published file names a *.github.io host, with or without a path after it.
2. Every <link rel="canonical"> and <meta property="og:url"> is absolute and on
   the production host, never a retired one and never a relative path.

Usage: python .github/checks/check_origins.py [root]
Exit: 0 clean, 1 a defect was found, 2 cannot scan.
"""

import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

PROD_HOSTS = {"agentic-architect.dev", "www.agentic-architect.dev"}

# The host token alone is enough: a retired origin with no path after it is the
# exact shape that slipped past a path-requiring regex in affiliate-engine #169.
RETIRED_RE = re.compile(
    r"(?<![\w.-])([a-z0-9][a-z0-9-]*\.github\.io)(?![\w.-])", re.IGNORECASE
)
CANON_RE = re.compile(
    r"<link\b[^>]*\brel\s*=\s*[\"']canonical[\"'][^>]*>", re.IGNORECASE
)
OGURL_RE = re.compile(
    r"<meta\b[^>]*\bproperty\s*=\s*[\"']og:url[\"'][^>]*>", re.IGNORECASE
)
HREF_RE = re.compile(r"\bhref\s*=\s*[\"']([^\"']*)[\"']", re.IGNORECASE)
CONTENT_RE = re.compile(r"\bcontent\s*=\s*[\"']([^\"']*)[\"']", re.IGNORECASE)

SCAN_SUFFIXES = (".html", ".htm", ".md", ".xml", ".json")
SKIP_DIRS = {".git", ".github", "node_modules", ".venv", "__pycache__", "work", "tmp"}


def iter_files(root):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
            continue
        if path.suffix.lower() in SCAN_SUFFIXES:
            yield path


def host_of(value):
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.hostname.lower().rstrip(".")


def check_file(path, rel):
    defects = []
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return ["%s: cannot read as UTF-8 (%s)" % (rel, exc.reason)]
    for lineno, line in enumerate(text.splitlines(), 1):
        for match in RETIRED_RE.finditer(line):
            defects.append(
                "%s:%d: retired origin %s in published text" % (rel, lineno, match.group(1))
            )
    if path.suffix.lower() not in (".html", ".htm"):
        return defects
    for regex, name, value_re in (
        (CANON_RE, "canonical", HREF_RE),
        (OGURL_RE, "og:url", CONTENT_RE),
    ):
        for match in regex.finditer(text):
            lineno = text.count("\n", 0, match.start()) + 1
            got = value_re.search(match.group(0))
            if not got:
                defects.append("%s:%d: %s tag carries no value" % (rel, lineno, name))
                continue
            value = got.group(1)
            host = host_of(value)
            if host is None:
                defects.append(
                    "%s:%d: %s is not an absolute http(s) URL: %s" % (rel, lineno, name, value)
                )
            elif host not in PROD_HOSTS:
                defects.append(
                    "%s:%d: %s points at %s, not the production host: %s"
                    % (rel, lineno, name, host, value)
                )
    return defects


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0] if argv else ".")
    root = root.resolve()
    if not root.is_dir():
        print("cannot scan %s: not a directory" % root)
        return 2
    defects = []
    files = 0
    canonicals = 0
    for path in iter_files(root):
        files += 1
        canonical_hits = len(CANON_RE.findall(path.read_text(encoding="utf-8", errors="replace"))) if path.suffix.lower() in (".html", ".htm") else 0
        canonicals += canonical_hits + (
            len(OGURL_RE.findall(path.read_text(encoding="utf-8", errors="replace")))
            if path.suffix.lower() in (".html", ".htm")
            else 0
        )
        defects.extend(check_file(path, path.relative_to(root).as_posix()))
    for defect in defects:
        print(defect)
    if defects:
        print("FAIL: %d defect(s) in %d file(s) scanned" % (len(defects), files))
        return 1
    print(
        "OK: %d file(s) scanned, %d canonical/og:url checked, 0 retired origins"
        % (files, canonicals)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
