"""Ad word gate: a sitemap page that serves the AdSense loader must carry >= 800 words of main text.

Why: Auto ads cannot be capped per page from the AdSense console (the site has 0 manual
<ins> units), so the only cap is the page itself. AdSense rejected the site on 5 Dec 2026
for low-value content; ads on a thin page is one of the gaps blocking a review request
(agentic-architect#92).

Rule: for every <loc> in sitemap.xml that resolves to a file in this tree, if the file
loads adsbygoogle.js then its <main> text - script/style/noscript/svg stripped, tags
removed, entities unescaped, whitespace split - must be at least MIN_WORDS words.
Independently of length, console errors and layout are other guards' business.

Where the loader is present the consent order is also checked: google-ads-head.js must
come before adsbygoogle.js in the file. It does not test the consent banner logic.

Blind spots, stated: it reads this tree, not the deployed site, and it does not follow
redirects; a sitemap URL with no file here is counted as missing and not judged (404s
are link_check.py's job).

Exit: 0 clean; 1 on any violation and when the tree cannot be read.
"""

import re
import sys
import tempfile
from html import unescape
from pathlib import Path

SITE = "https://agentic-architect.dev"
MIN_WORDS = 800
LOADER = "pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"
CONSENT = "google-ads-head.js"

MAIN = re.compile(r"<main\b[^>]*>(.*?)</main>", re.S | re.I)
DROP = re.compile(r"<(script|style|noscript|svg)\b.*?</\1>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)


def word_count(text):
    """Words of main text: <main> scope when present, scripts/styles/svg removed."""
    m = MAIN.search(text)
    body = m.group(1) if m else text
    body = DROP.sub(" ", body)
    body = TAG.sub(" ", body)
    return len(unescape(body).split())


def sitemap_pages(root):
    root = Path(root)
    sm = root / "sitemap.xml"
    if not sm.is_file():
        raise SystemExit("cannot read %s" % sm)
    out = []
    for loc in LOC.findall(sm.read_text(encoding="utf-8")):
        if not loc.startswith(SITE):
            continue
        rel = loc[len(SITE):].lstrip("/")
        last = rel.rsplit("/", 1)[-1]
        if rel == "" or rel.endswith("/"):
            rel += "index.html"
        elif "." not in last:
            rel += "/index.html"
        out.append((loc, rel, root / rel))
    return out


def scan(root):
    bad = []
    stats = {"pages": 0, "loader": 0, "missing": 0}
    for _loc, rel, f in sitemap_pages(root):
        if not f.is_file():
            stats["missing"] += 1
            continue
        stats["pages"] += 1
        text = f.read_text(encoding="utf-8")
        if LOADER not in text:
            continue
        stats["loader"] += 1
        n = word_count(text)
        if n < MIN_WORDS:
            bad.append("%s: %d words of main text while serving the loader (min %d)" % (rel, n, MIN_WORDS))
        c = text.find(CONSENT)
        if c < 0 or c > text.find(LOADER):
            bad.append("%s: consent order - google-ads-head.js must precede adsbygoogle.js" % rel)
    return bad, stats


def selftest():
    thin = "<main><p>" + " ".join(["word"] * 50) + "</p></main>"
    thick = "<main><p>" + " ".join(["word"] * 800) + "</p></main>"
    loader = '<script async src="https://' + LOADER + '?client=ca-pub-1" crossorigin="anonymous"></script>'
    consent = '<script src="../google-ads-head.js"></script>'
    cases = [
        ("thin page + loader", thin, consent + loader, 1),
        ("thick page + loader", thick, consent + loader, 0),
        ("thin page, no loader", thin, consent, 0),
        ("thick page, loader before consent", thick, loader + consent, 1),
        ("thin page, script text not counted", thin.replace("</p>", '<script>var a="' + "x " * 900 + '";</script></p>'), consent + loader, 1),
    ]
    fails = 0
    for name, body, head, want in cases:
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "sitemap.xml").write_text(
                '<?xml version="1.0" encoding="UTF-8"?><urlset><url><loc>' + SITE + '/</loc></url></urlset>',
                encoding="utf-8", newline="\n")
            (d / "index.html").write_text(
                "<html><head>" + head + "</head><body>" + body + "</body></html>",
                encoding="utf-8", newline="\n")
            bad, _ = scan(d)
            ok = len(bad) == want
            fails += 0 if ok else 1
            print(("ok   " if ok else "FAIL ") + name + " -> %d violation(s), want %d" % (len(bad), want))
    print("self-test: %d of %d cases passed" % (len(cases) - fails, len(cases)))
    return 0 if fails == 0 else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    root = Path(argv[1]) if len(argv) > 1 else Path(".")
    bad, stats = scan(root)
    for b in bad:
        print("VIOLATION " + b)
    print("Ad word gate: %d sitemap page(s) read, %d serve the loader, %d missing; %d violation(s)"
          % (stats["pages"], stats["loader"], stats["missing"], len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
