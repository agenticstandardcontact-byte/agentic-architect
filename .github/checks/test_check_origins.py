"""Self-test for check_origins.py: every rule must fail on its own defect.

A guard that has gone blind passes by being quiet, so each case below plants one
defect in a throwaway tree and asserts the guard names it.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

GUARD = Path(__file__).with_name("check_origins.py")

CLEAN = (
    '<!doctype html><html><head>'
    '<link rel="canonical" href="https://agentic-architect.dev/blog/x.html">'
    '<meta property="og:url" content="https://agentic-architect.dev/blog/x.html">'
    "</head><body><p>Built by a senior .NET developer.</p></body></html>"
)


def build(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def run(root):
    result = subprocess.run(
        [sys.executable, str(GUARD), str(root)], capture_output=True
    )
    return (
        result.returncode,
        result.stdout.decode("utf-8", "replace"),
        result.stderr.decode("utf-8", "replace"),
    )


def case(label, files, expect_rc, expect_text=None, skip_default=True):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        if not skip_default:
            pass
        for name, text in files.items():
            build(root, name, text)
        rc, out, err = run(root)
        blob = out + err
        ok = rc == expect_rc and (expect_text is None or expect_text in blob)
        return ok, label, expect_rc, rc, blob.strip()[:300]


def main():
    retired = "agenticstandardcontact-byte.github.io"
    cases = [
        ("clean page passes", {"blog/x.html": CLEAN}, 0, "0 retired origins"),
        (
            "retired host with a path fails",
            {"blog/x.html": CLEAN + "<!-- " + retired + "/agentic-architect/ -->"},
            1,
            retired,
        ),
        (
            "bare retired host with no path fails",
            {"blog/x.html": CLEAN + "<!-- https://" + retired + " -->"},
            1,
            retired,
        ),
        (
            "retired host in sitemap.xml fails",
            {"sitemap.xml": '<urlset><url><loc>https://' + retired + "/x</loc></url></urlset>"},
            1,
            "sitemap.xml:1",
        ),
        (
            "canonical on a retired host fails",
            {
                "blog/y.html": CLEAN.replace(
                    '<link rel="canonical" href="https://agentic-architect.dev/blog/x.html">',
                    '<link rel="canonical" href="https://' + retired + '/agentic-architect/">',
                )
            },
            1,
            "blog/y.html:1",
        ),
        (
            "relative canonical fails",
            {
                "blog/z.html": CLEAN.replace(
                    "https://agentic-architect.dev/blog/x.html", "/blog/z.html"
                )
            },
            1,
            "not an absolute http(s) URL",
        ),
        (
            "og:url on a foreign host fails",
            {
                "blog/w.html": CLEAN.replace(
                    'content="https://agentic-architect.dev/blog/x.html"',
                    'content="https://example.com/blog/w.html"',
                )
            },
            1,
            "not the production host",
        ),
        (
            "guard files are not scanned",
            {".github/checks/note.md": "retired: " + retired},
            0,
            "0 retired origins",
        ),
    ]
    passed = 0
    failures = []
    for label, files, expect_rc, expect_text in cases:
        try:
            ok, label, want, got, blob = case(label, files, expect_rc, expect_text)
        except Exception as exc:  # noqa: BLE001 - a crash is a failed case
            ok, label, want, got, blob = False, label, expect_rc, -1, repr(exc)
        if ok:
            passed += 1
        else:
            failures.append("%s: wanted rc %d, got rc %d (%s)" % (label, want, got, blob))
    for line in failures:
        print("FAIL", line)
    print("all %d cases passed" % passed if not failures else "%d of %d cases failed" % (len(failures), len(cases)))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
