#!/usr/bin/env python3
"""Content-Type charset guard for staticwebapp.config.json (site #112).

Azure Static Web Apps takes a file's Content-Type from the `mimeTypes` map in
staticwebapp.config.json and sends exactly that string. A bare "text/plain"
reaches the reader with no charset, so the browser has to guess - and a guess
in the CP1252 direction is how a pound sign or an em dash arrives as mojibake.
`.md` was given a charset before (PR #109); `.mdc` was left behind, and
/arch-core-lite.mdc already carries non-ASCII bytes, so the guess was live.

Usage: python check_mime_charset.py [path]
  path may be the config file or a directory containing it; default is the
  config in the current directory, so `check_mime_charset.py .` matches the
  other checks wired into verify-utf8.yml.

Rules:
  1. `.md` and `.mdc` must both be present and map to a text/* type that
     carries charset=utf-8.
  2. Every other entry whose value starts with "text/" must carry
     charset=utf-8 too.
  3. No entry may have a blank or whitespace-only value.

Exit code 0 clean, 1 on any violation.

Out of scope, deliberately: the header the deployment actually sends. This
reads the config that produces it; a post-deploy HEAD is QA's check.
"""

import json
import pathlib
import sys

CONFIG = "staticwebapp.config.json"
REQUIRED = {
    ".md": "text/markdown",
    ".mdc": "text/plain",
}
CHARSET = "charset=utf-8"


def resolve(path=CONFIG):
    p = pathlib.Path(path)
    return p / CONFIG if p.is_dir() else p


def load_mime(path=CONFIG):
    with open(str(resolve(path)), "r", encoding="utf-8") as fh:
        data = json.load(fh)
    mime = data.get("mimeTypes")
    if not isinstance(mime, dict):
        raise ValueError("%s has no mimeTypes object" % path)
    return mime


def violations(mime):
    out = []
    for ext in sorted(REQUIRED):
        want = REQUIRED[ext]
        if ext not in mime:
            out.append("mimeTypes is missing the %r entry" % ext)
            continue
        value = (mime[ext] or "").strip()
        lowered = value.lower()
        if not (lowered == want or lowered.startswith(want + ";")):
            out.append("%s is %r, expected %s" % (ext, value, want))
        elif CHARSET not in lowered:
            out.append("%s is %r - a text response with no %s" % (ext, value, CHARSET))
    for ext in sorted(mime):
        if ext in REQUIRED:
            continue
        value = (mime[ext] or "").strip()
        if not value:
            out.append("%s has a blank Content-Type" % ext)
        elif value.lower().startswith("text/") and CHARSET not in value.lower():
            out.append("%s is %r - a text response with no %s" % (ext, value, CHARSET))
    return out


def main(argv):
    path = argv[1] if len(argv) > 1 else CONFIG
    try:
        mime = load_mime(path)
    except (OSError, ValueError) as exc:
        print("FAIL: cannot read %s: %s" % (path, exc))
        return 1
    bad = violations(mime)
    if bad:
        print("FAIL: %d Content-Type problem(s) in %s" % (len(bad), path))
        for line in bad:
            print("  - %s" % line)
        return 1
    print("OK: %d Content-Type entries, text types declare %s (%s)"
          % (len(mime), CHARSET, path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
