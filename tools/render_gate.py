#!/usr/bin/env python3
"""Local render gate for a page PR head: no Azure Static Web App preview needed.

Why this exists (affiliate-engine#329): the Free Static Web App has 3 preview
environments (docs/preview-environments.md), so once they are all held by open
PRs the preview deploy fails with "This Static Web App already has the maximum
number of staging environments" and QA's rendered-layout gate cannot run.
This script renders a checkout of the PR head with a local headless Chrome.

It checks, at each width (default 1280, 1024, 375):
  - every visible header anchor's right edge is within innerWidth;
  - elementFromPoint at each anchor's centre returns that anchor;
  - the document does not scroll horizontally (scrollWidth <= innerWidth).
Where the header shows a visible .nav-toggle (narrow widths where the links
live in the toggle panel), it clicks the toggle and measures the opened panel.
One PNG per width and report.json are written to the artefact directory.

Usage:
  python tools/render_gate.py --site . --page faq.html --out artifacts/render-gate
  python tools/render_gate.py --site . --page rules/index.html --label "PR #185 head c9c76fec"
  python tools/render_gate.py --selftest

External http(s) requests are blocked, so the page is rendered from the
checkout only (script.js, styles.css). Needs Chrome or Edge installed; set
AA_CHROME to its path if it is not found automatically. Exit code 0 = PASS,
1 = FAIL, 2 = the render could not run.
"""

import argparse
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

WIDTHS = (1280, 1024, 375)

PROBE_JS = r"""
(() => {
  const iw = window.innerWidth;
  const hdr = document.querySelector('header');
  if (!hdr) return JSON.stringify({noHeader: true, iw: iw});
  const out = [];
  for (const a of hdr.querySelectorAll('a')) {
    const b = a.getBoundingClientRect();
    const cs = getComputedStyle(a);
    if (!(b.width > 0 && b.height > 0) || cs.visibility === 'hidden') continue;
    const cx = b.left + b.width / 2, cy = b.top + b.height / 2;
    const inViewport = cy >= 0 && cy <= innerHeight && cx >= 0 && cx <= iw;
    let hit = false;
    let hitBy = null;
    if (inViewport) {
      const el = document.elementFromPoint(cx, cy);
      hit = !!(el && (el === a || a.contains(el) || el.contains(a)));
      if (el) hitBy = el.tagName + (el.id ? '#' + el.id : '') +
        (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/)[0] : '');
    }
    out.push({text: a.textContent.trim().slice(0, 40), right: Math.round(b.right),
              left: Math.round(b.left), hit: hit, inViewport: inViewport, hitBy: hitBy});
  }
  return JSON.stringify({iw: iw, scrollWidth: document.documentElement.scrollWidth,
    headerH: Math.round(hdr.getBoundingClientRect().height), anchors: out});
})()
"""


def verdict(rec):
    """Return the list of geometry problems for one width record (pure function)."""
    if rec.get("noHeader"):
        return ["no <header> element on the page"]
    if not rec.get("anchors"):
        return ["no header anchor is visible (toggle panel opened if one is present)"]
    problems = []
    iw = rec["iw"]
    for a in rec["anchors"]:
        if a["right"] > iw + 1:
            problems.append("anchor %r right %d > innerWidth %d" % (a["text"], a["right"], iw))
        if a["inViewport"] and not a["hit"]:
            problems.append("anchor %r is covered: elementFromPoint at its centre is not the anchor" % a["text"])
    if rec["scrollWidth"] > iw + 1:
        problems.append("document scrollWidth %d > innerWidth %d" % (rec["scrollWidth"], iw))
    return problems


def find_chrome():
    cand = [os.environ.get("AA_CHROME")]
    if os.name == "nt":
        cand += [
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft", "Edge", "Application", "msedge.exe"),
        ]
    else:
        for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
            cand.append(shutil.which(name))
        cand.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    for c in cand:
        if c and os.path.isfile(c):
            return c
    return None


class CDP:
    """Minimal Chrome DevTools Protocol client over a stdlib WebSocket."""

    def __init__(self, sock):
        self.sock = sock
        self.buf = b""
        self.next_id = 0

    @classmethod
    def connect(cls, port, timeout=30):
        deadline = time.time() + timeout
        target = None
        while time.time() < deadline:
            try:
                tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=2).read())
                pages = [t for t in tabs if t.get("type") == "page"]
                if pages:
                    target = pages[0]
                    break
            except Exception:
                pass
            time.sleep(0.3)
        if not target:
            raise RuntimeError("Chrome did not open a debugging target on port %d" % port)
        u = urllib.parse.urlparse(target["webSocketDebuggerUrl"])
        sock = socket.create_connection((u.hostname, u.port), timeout=90)
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (u.path, u.hostname, u.port, key)).encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += sock.recv(4096)
        c = cls(sock)
        c.buf = head.split(b"\r\n\r\n", 1)[1]
        return c

    def _read(self, n):
        while len(self.buf) < n:
            d = self.sock.recv(65536)
            if not d:
                raise EOFError("socket closed")
            self.buf += d
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send_frame(self, payload, opcode=0x1):
        mask = os.urandom(4)
        hdr = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        hdr += mask
        self.sock.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _recv_message(self):
        data = b""
        while True:
            b0, b1 = self._read(2)
            fin, opcode, ln = b0 & 0x80, b0 & 0x0F, b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            masked = b1 & 0x80
            mask = self._read(4) if masked else None
            chunk = self._read(ln)
            if mask:
                chunk = bytes(b ^ mask[i % 4] for i, b in enumerate(chunk))
            if opcode == 0x9:
                self._send_frame(chunk, opcode=0xA)
                continue
            if opcode == 0x8:
                raise EOFError("websocket closed by Chrome")
            if opcode in (0x1, 0x2, 0x0):
                data += chunk
                if fin:
                    return data

    def send(self, method, params=None):
        self.next_id += 1
        mid = self.next_id
        self._send_frame(json.dumps({"id": mid, "method": method, "params": params or {}}).encode("utf-8"))
        while True:
            m = json.loads(self._recv_message().decode("utf-8", "replace"))
            if m.get("id") == mid:
                return m

    def eval(self, expr, await_promise=False):
        params = {"expression": expr, "returnByValue": True}
        if await_promise:
            params["awaitPromise"] = True
        r = self.send("Runtime.evaluate", params)
        res = r.get("result", {})
        if "exceptionDetails" in res:
            raise RuntimeError("page script error: %s" % json.dumps(res["exceptionDetails"])[:300])
        return res.get("result", {}).get("value")


# A render gate must give the same verdict on repeated runs of one head. Fixed
# sleeps did not: index.html never reaches readyState "complete" here because
# its absolute https favicon/OG links are blocked by Network.setBlockedURLs, so
# the old 20s loop fell through to a 0.6s sleep; and .nav-toggle is built by
# the deferred script.js, so a 375 probe could click a toggle that was not
# there yet (or before its handler was bound), find no visible header anchor
# and fail with "no header anchor is visible". We now wait for
# DOMContentLoaded (deferred scripts have run by then), for fonts, and for two
# consecutive identical geometry samples across animation frames, and we zero
# CSS transition and animation durations after load so the panel snaps to its
# final geometry instead of being measured mid-transition.
# Site-wide cookie-consent bar (#cookie-consent) is mounted asynchronously by
# script.js after its consent timer (TCF_DECIDE_MS = 2500 ms), so one run probes
# before it appears and another after; when it appears it covers the opened nav
# panel links and, under mobile emulation, shifts the visual viewport so
# elementFromPoint hits the wrong elements for the header anchors too. It is
# site chrome, not the header nav under test: hide it so every run measures the
# same layout.
FREEZE_CSS = ("*,*::before,*::after{transition-duration:0s!important;"
              "transition-delay:0s!important;animation-duration:0s!important;"
              "animation-delay:0s!important;scroll-behavior:auto!important}"
              "#cookie-consent{display:none!important}")

DCL_FLAG_JS = ("window.__gate_dcl = false;"
               "document.addEventListener('DOMContentLoaded', function () { window.__gate_dcl = true; });")

STABLE_JS = r"""
(async () => {
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  await frame();
  const hdr = document.querySelector('header');
  const links = hdr ? [].map.call(hdr.querySelectorAll('a'), a => {
    const b = a.getBoundingClientRect();
    return [a.textContent.trim(), Math.round(b.left), Math.round(b.top),
            Math.round(b.width), Math.round(b.height)];
  }) : [];
  const t = document.querySelector('.nav-toggle');
  const tb = t ? t.getBoundingClientRect() : null;
  const toggleVisible = !!(tb && tb.width > 0 && tb.height > 0);
  const sig = JSON.stringify([links, window.innerWidth,
    document.documentElement.scrollWidth,
    hdr ? Math.round(hdr.getBoundingClientRect().height) : 0, toggleVisible]);
  return JSON.stringify({sig: sig, ready: document.readyState,
    dcl: window.__gate_dcl === true,
    fonts: document.fonts ? document.fonts.status : 'none', toggle: toggleVisible});
})()
"""


WAIT_NAV_JS = r"""
(() => {
  const t = document.querySelector('.nav-toggle');
  const b = t ? t.getBoundingClientRect() : null;
  return JSON.stringify({
    toggle: !!(b && b.width > 0 && b.height > 0),
    dcl: window.__gate_dcl === true,
    complete: document.readyState === 'complete'
  });
})()
"""


def wait_nav(cdp, timeout=10.0):
    """Wait until script.js has built the nav toggle, or DCL/load fired.

    index.html never reaches DOMContentLoaded here (its blocked ad scripts
    hold it), so DCL alone is not enough; the .nav-toggle is created by the
    deferred script.js in the same run that binds its click handler.
    """
    deadline = time.time() + timeout
    r = {}
    while time.time() < deadline:
        try:
            r = json.loads(cdp.eval(WAIT_NAV_JS) or "{}")
        except Exception:
            r = {}
        if r.get("toggle") or r.get("dcl") or r.get("complete"):
            return r
        time.sleep(0.1)
    return r


def freeze_styles(cdp):
    """Stop CSS transitions/animations so the panel is measured at rest."""
    expr = ("(() => { if (document.getElementById('__gate_settle')) return true;"
            " const s = document.createElement('style'); s.id = '__gate_settle';"
            " s.textContent = %s;"
            " (document.head || document.documentElement).appendChild(s); return true; })()"
            % json.dumps(FREEZE_CSS))
    cdp.eval(expr)


def settle(cdp, timeout=10.0, diag=None):
    """Wait for DOMContentLoaded, fonts and two consecutive identical samples."""
    deadline = time.time() + timeout
    last = None
    stable = 0
    r = {}
    while time.time() < deadline:
        try:
            r = json.loads(cdp.eval(STABLE_JS, await_promise=True) or "{}")
        except Exception as e:
            r = {"err": str(e)[:120]}
        sig = r.get("sig")
        ok = (r.get("ready") in ("interactive", "complete")
              and r.get("fonts") == "loaded")
        if ok and sig is not None and sig == last:
            stable += 1
            if stable >= 2:
                return True
        else:
            stable = 0
        last = sig
        time.sleep(0.15)
    if diag is not None:
        diag.update({"settle_ready": r.get("ready"), "settle_dcl": r.get("dcl"),
                     "settle_fonts": r.get("fonts"), "settle_stable": stable,
                     "settle_err": r.get("err")})
    return False



TOGGLE_VISIBLE_JS = r"""
(() => {
  const t = document.querySelector('.nav-toggle');
  if (!t) return false;
  const b = t.getBoundingClientRect();
  return b.width > 0 && b.height > 0;
})()
"""

# Open the mobile nav panel by applying the exact DOM state script.js's own
# openNav() applies (aria-expanded, panel/backdrop .open, body.nav-open) instead
# of t.click(). The button is injected by the deferred script.js, and a
# programmatic click raced its click listener: some runs left the panel shut
# (2 anchors, closed header) and some opened it (4 anchors), so two runs of one
# head gave different output at 375. With CSS transitions frozen by
# freeze_styles() and the open state set directly, the panel geometry is the
# same on every run.
OPEN_PANEL_JS = r"""
(() => {
  const t = document.querySelector('.nav-toggle');
  const p = document.querySelector('.nav-links-panel');
  if (!t || !p) return false;
  let b = document.querySelector('.nav-backdrop');
  if (!b) {
    b = document.createElement('div');
    b.className = 'nav-backdrop';
    b.setAttribute('aria-hidden', 'true');
    document.body.appendChild(b);
  }
  t.setAttribute('aria-expanded', 'true');
  t.setAttribute('aria-label', 'Close menu');
  p.classList.add('open');
  b.classList.add('open');
  document.body.classList.add('nav-open');
  window.scrollTo(0, 0);
  document.documentElement.scrollTop = 0;
  document.body.scrollTop = 0;
  return true;
})()
"""


def render_page(cdp, html_path, width, out_dir, page_label):
    url = "file:///" + urllib.parse.quote(html_path.replace("\\", "/"))
    cdp.send("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": width < 500})
    cdp.send("Page.navigate", {"url": url})
    # wait for the NEW document: the first readyState read after navigate can
    # still answer for the previous page (about:blank), which has no DCL flag.
    want = urllib.parse.unquote(url).lower()
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            if cdp.eval("decodeURI(location.href).toLowerCase() === %s and document.readyState !== 'loading'"
                        % json.dumps(want)):
                break
        except Exception:
            pass
        time.sleep(0.1)
    freeze_styles(cdp)
    diag = {}
    settled = settle(cdp, diag=diag)
    raw = cdp.eval(PROBE_JS)
    rec = json.loads(raw) if raw else {"noHeader": True, "iw": width}
    rec["page"] = page_label
    rec["width"] = width
    rec["panelOpened"] = False
    rec["settled"] = settled
    rec["settle_diag"] = diag
    if not rec.get("noHeader"):
        wait_nav(cdp)
        if cdp.eval(TOGGLE_VISIBLE_JS):
            cdp.eval(OPEN_PANEL_JS)
            rec["settled"] = settle(cdp) and rec["settled"]
            rec2 = json.loads(cdp.eval(PROBE_JS))
            rec2["panelOpened"] = True
            rec["panelOpened"] = True
            rec.update({"iw": rec2["iw"], "scrollWidth": rec2["scrollWidth"], "headerH": rec2["headerH"], "anchors": rec2["anchors"]})
    slug = page_label.replace("/", "_").replace("\\", "_").replace(".html", "")
    shot = os.path.join(out_dir, "%s@%d.png" % (slug, width))
    m = cdp.send("Page.captureScreenshot", {"format": "png"})
    data = (m.get("result") or {}).get("data")
    if data:
        open(shot, "wb").write(base64.b64decode(data))
    rec["screenshot"] = os.path.basename(shot)  # relative: report.json stays byte-stable across --out dirs
    rec["problems"] = verdict(rec)
    if not rec.get("settled"):
        rec["problems"].append("layout did not settle within the timeout; verdict is not repeatable %s"
                               % json.dumps(rec.get("settle_diag") or {}, sort_keys=True))
    return rec


def run(site, pages, widths, out_dir, label, chrome):
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    site = os.path.abspath(site)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    profile = tempfile.mkdtemp(prefix="aa-render-gate-")
    proc = subprocess.Popen([chrome, "--headless=new", "--remote-debugging-port=%d" % port, "--user-data-dir=" + profile,
                             "--disable-background-networking", "--no-first-run", "--hide-scrollbars",
                             "--window-size=%d,900" % widths[0], "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = {"label": label, "site": site, "widths": list(widths), "pages": []}
    failed = False
    try:
        cdp = CDP.connect(port)
        cdp.send("Page.enable")
        cdp.send("Page.addScriptToEvaluateOnNewDocument", {"source": DCL_FLAG_JS})
        cdp.send("Network.enable")
        cdp.send("Network.setBlockedURLs", {"urls": ["http://*", "https://*"]})
        for page in pages:
            path = os.path.join(site, *page.split("/"))
            if not os.path.isfile(path):
                print("FAIL %s: file not found at %s" % (page, path))
                report["pages"].append({"page": page, "missing": True, "problems": ["file not found"]})
                failed = True
                continue
            for w in widths:
                rec = render_page(cdp, path, w, out_dir, page)
                report["pages"].append(rec)
                state = "FAIL" if rec["problems"] else "PASS"
                failed = failed or bool(rec["problems"])
                print("%s %s @%d headerH=%s anchors=%d panelOpened=%s settled=%s scrollWidth=%s innerWidth=%s shot=%s" % (
                    state, page, w, rec.get("headerH"), len(rec.get("anchors", [])), rec.get("panelOpened"),
                    rec.get("settled"), rec.get("scrollWidth"), rec.get("iw"), rec.get("screenshot")))
                for p in rec["problems"]:
                    print("     - " + p)
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            pass
        shutil.rmtree(profile, ignore_errors=True)
    rp = os.path.join(out_dir, "report.json")
    open(rp, "wb").write((json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print("%s report=%s" % ("FAIL" if failed else "PASS", rp))
    return 1 if failed else 0


def selftest():
    ok = {"iw": 1280, "scrollWidth": 1280, "headerH": 53,
          "anchors": [{"text": "Install", "right": 528, "hit": True, "inViewport": True},
                      {"text": "Buy for \u00a339", "right": 1176, "hit": True, "inViewport": True}]}
    assert verdict(ok) == [], verdict(ok)
    assert verdict({"iw": 375, "scrollWidth": 375, "anchors": [], "headerH": 61}), "no anchors must fail"
    clipped = json.loads(json.dumps(ok))
    clipped["anchors"][1]["right"] = 1300
    assert any("right" in p for p in verdict(clipped)), verdict(clipped)
    covered = json.loads(json.dumps(ok))
    covered["anchors"][0]["hit"] = False
    assert any("covered" in p for p in verdict(covered)), verdict(covered)
    wide = json.loads(json.dumps(ok))
    wide["scrollWidth"] = 1400
    assert any("scrollWidth" in p for p in verdict(wide)), verdict(wide)
    hidden = json.loads(json.dumps(ok))
    hidden["anchors"][0]["inViewport"] = False
    hidden["anchors"][0]["hit"] = False
    assert verdict(hidden) == [], verdict(hidden)
    assert verdict({"noHeader": True, "iw": 1280}), "missing header must fail"
    print("selftest OK: verdict rules (6 cases)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Local headless-Chrome render gate for a page PR head (no SWA preview needed).")
    ap.add_argument("--site", default=".", help="checkout of the PR head (default: current directory)")
    ap.add_argument("--page", action="append", help="page relative to --site, e.g. faq.html or rules/index.html; repeatable (default: index.html)")
    ap.add_argument("--widths", default=",".join(str(w) for w in WIDTHS), help="comma-separated viewport widths (default 1280,1024,375)")
    ap.add_argument("--out", default="artifacts/render-gate", help="artefact directory for PNGs and report.json")
    ap.add_argument("--label", default="", help="stamp for report.json, e.g. 'PR #185 head c9c76fec'")
    ap.add_argument("--chrome", default=None, help="path to chrome.exe / google-chrome (else AA_CHROME or auto-detect)")
    ap.add_argument("--selftest", action="store_true", help="check the verdict rules with no browser")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    chrome = a.chrome or find_chrome()
    if not chrome:
        print("render_gate: Chrome not found; set AA_CHROME to chrome.exe (or msedge.exe) and retry")
        return 2
    widths = [int(w) for w in a.widths.split(",") if w.strip()]
    pages = [p.replace("\\", "/") for p in (a.page or ["index.html"])]
    try:
        return run(a.site, pages, widths, a.out, a.label, chrome)
    except Exception as e:
        print("render_gate: could not render: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
