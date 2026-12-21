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
    if (inViewport) {
      const el = document.elementFromPoint(cx, cy);
      hit = !!(el && (el === a || a.contains(el) || el.contains(a)));
    }
    out.push({text: a.textContent.trim().slice(0, 40), right: Math.round(b.right),
              left: Math.round(b.left), hit: hit, inViewport: inViewport});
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

    def eval(self, expr):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        res = r.get("result", {})
        if "exceptionDetails" in res:
            raise RuntimeError("page script error: %s" % json.dumps(res["exceptionDetails"])[:300])
        return res.get("result", {}).get("value")


def render_page(cdp, html_path, width, out_dir, page_label):
    url = "file:///" + urllib.parse.quote(html_path.replace("\\", "/"))
    cdp.send("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": width < 500})
    cdp.send("Page.navigate", {"url": url})
    deadline = time.time() + 20
    while time.time() < deadline:
        time.sleep(0.25)
        if cdp.eval("document.readyState") == "complete":
            break
    time.sleep(0.6)
    raw = cdp.eval(PROBE_JS)
    rec = json.loads(raw) if raw else {"noHeader": True, "iw": width}
    rec["page"] = page_label
    rec["width"] = width
    rec["panelOpened"] = False
    if not rec.get("noHeader"):
        if cdp.eval("(() => { const t = document.querySelector('.nav-toggle'); if (!t) return false; const b = t.getBoundingClientRect(); if (!(b.width > 0 && b.height > 0)) return false; t.click(); return true; })()"):
            time.sleep(0.5)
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
    rec["screenshot"] = shot
    rec["problems"] = verdict(rec)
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
                print("%s %s @%d headerH=%s anchors=%d panelOpened=%s scrollWidth=%s innerWidth=%s shot=%s" % (
                    state, page, w, rec.get("headerH"), len(rec.get("anchors", [])), rec.get("panelOpened"),
                    rec.get("scrollWidth"), rec.get("iw"), rec.get("screenshot")))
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
