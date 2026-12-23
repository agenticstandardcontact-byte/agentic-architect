# -*- coding: utf-8 -*-
"""AA#226 guard: every HTML page in the site carries the Cloudflare Web Analytics beacon
exactly once, inside its <head>, with the agentic-architect.dev token.

Usage: python .github/checks/check_cf_beacon.py .   (exit 0 = OK, 1 = FAIL)
Skips tools/, node_modules/ and Google's site-verification file, as gen_global_chrome.py does.
"""
import os, re, sys

TOKEN = 'fc1af782db854e1da82058d1582557f9'

def page_files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ('node_modules', '.git', 'tools', 'artifacts')]
        for fn in filenames:
            if fn.endswith('.html') and fn != 'google155117aeb0b20527.html':
                out.append(os.path.relpath(os.path.join(dirpath, fn), root).replace('\\', '/'))
    return sorted(out)

def check(root):
    bad = []
    files = page_files(root)
    for rel in files:
        t = open(os.path.join(root, rel), encoding='utf-8').read()
        m = re.search(r'<head\b[^>]*>([\s\S]*?)</head>', t, re.I)
        head = m.group(1) if m else ''
        n_head = head.count(TOKEN)
        n_all = t.count(TOKEN)
        n_script = len(re.findall(r'<script[^>]*static\.cloudflareinsights\.com/beacon\.min\.js[^>]*>', head))
        if n_head != 1 or n_all != 1 or n_script < 1:
            bad.append('%s: token in head=%d, on page=%d, beacon script in head=%d' % (rel, n_head, n_all, n_script))
    return files, bad

if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    files, bad = check(root)
    if bad:
        print('cf-beacon check: FAIL - %d of %d pages' % (len(bad), len(files)))
        for b in bad:
            print('  ' + b)
        sys.exit(1)
    print('cf-beacon check: OK - %d of %d pages carry the beacon once in <head>' % (len(files), len(files)))
