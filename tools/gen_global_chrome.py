# -*- coding: utf-8 -*-
# A2 global chrome generator: one header, one footer, one sticky bar (DESIGN.md section 4)
import glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if os.path.basename(os.path.dirname(os.path.abspath(__file__))) == 'tools' else r'C:\AI\Projects\aa348'
os.chdir(ROOT)

def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

BRAND = ('<span class="brand-mono" aria-hidden="true"><span class="brand-bracket">[</span>'
         '<span class="brand-name">agentic-architect</span><span class="brand-bracket">]</span></span>')

TOPBAR = [('learn/', 'Quick Fixes', 'learn'), ('hardware/', 'Hardware', 'hardware'),
          ('about.html', 'About', 'about'), ('contact.html', 'Contact', 'contact'), ('feed.xml', 'RSS', 'rss')]
DOCS = [('docs/install.html', 'Install &amp; verify', 'docs/install.html'),
        ('docs/ci.html', 'CI', 'docs/ci.html'),
        ('docs/editors.html', 'Where the analyzer runs', 'docs/editors.html'),
        ('docs/suppress.html', 'Suppressing a rule', 'docs/suppress.html'),
        ('rules/', 'Rule reference', 'rules/')]

def cur_for(rel):
    # rel: posix path of page from site root
    if rel in ('index.html', ''): return {'home'}
    if rel == 'guardrails.html': return {'guardrails'}
    if rel == 'compare.html': return {'compare'}
    if rel == 'faq.html': return {'faq'}
    if rel == 'about.html': return {'about'}
    if rel == 'contact.html': return {'contact'}
    for d in ('blog', 'learn', 'hardware'):
        if rel.startswith(d + '/'): return {d}
    if rel in ('docs/install.html', 'docs/ci.html', 'docs/editors.html', 'docs/suppress.html', 'rules/index.html', 'rules/'):
        return {'docs', 'docs:' + rel, 'install' if rel == 'docs/install.html' else 'rules'}
    if rel.startswith('docs/') or rel.startswith('rules/'):
        return {'docs'}
    return set()

def prefix_for(rel):
    depth = rel.count('/')
    return '' if depth == 0 else '../' * depth

PRIM = [('docs/install.html', 'Install', 'install'), ('rules/', 'Rules', 'rules'),
        ('compare.html', 'Compare', 'compare'), ('faq.html', 'FAQ', 'faq'), ('blog/', 'Blog', 'blog')]

def header_html(p, cur):
    def ac(key):
        return ' aria-current="page"' if key in cur else ''
    home_h = p or './'
    prim = ''.join('<a href="%s%s"%s>%s</a>' % (p, h, ac(k), t) for h, t, k in PRIM)
    meta = ''.join('<a href="%s"%s>%s</a>' % (p + h, ac(k), t) for h, t, k in TOPBAR)
    free = '<a href="https://www.nuget.org/packages/AgenticArchitect.Guardrails" class="btn btn-ghost btn-sm nav-cta-free">Free package</a>'
    buy = '<a href="https://payhip.com/b/iBgnh" class="btn btn-primary btn-sm nav-cta-buy">Buy for &pound;39</a>'
    return ('<header class="nav aa-global">\n'
            '  <div class="aa-topbar">\n'
            '    <div class="container aa-topbar-inner">\n'
            '      <div class="aa-topbar-group">%s</div>\n'
            '    </div>\n'
            '  </div>\n'
            '  <div class="aa-navbar">\n'
            '    <div class="container nav-inner">\n'
            '      <a href="%s" class="brand" aria-label="Agentic Architect home">%s</a>\n'
            '      <nav id="navMenu" class="nav-links nav-links-panel" aria-label="Primary">%s'
            '<div class="aa-mobile-ctas">%s%s</div>'
            '<div class="aa-mobile-meta">%s</div></nav>\n'
            '      <div class="nav-ctas">%s%s</div>\n'
            '      <button type="button" class="nav-toggle" aria-expanded="false" aria-controls="navMenu" aria-label="Open menu"><span class="nav-toggle-icon" aria-hidden="true"><span></span><span></span><span></span></span></button>\n'
            '    </div>\n'
            '  </div>\n'
            '</header>') % (meta, home_h, BRAND, prim, free, buy, meta, free, buy)

def footer_html(p):
    def prod(h, t, **kw):
        return (h if h.startswith(('http', 'mailto:')) else p + h, t)
    cols = [
        ('Product', [('#rules', 'The Two Rules'), ('guardrails.html', 'Guardrail suite'), ('#pricing', 'Pricing'),
                     ('#faq', 'FAQ'), ('compare.html', 'Cursor rules vs analyzers'), ('trust.html', 'Trust and provenance'),
                     ('hardware/', 'Hardware'), ('learn/', 'Quick Fixes'), ('#resources', 'Guides')]),
        ('Support', [('mailto:agenticstandardcontact@gmail.com', 'Email Support')]),
        ('Legal', [('privacy-policy.html', 'Privacy Policy'), ('#', 'Cookie settings'), ('terms-of-service.html', 'Terms of Service'),
                   ('affiliate-disclosure.html', 'Affiliate Disclosure')]),
        ('Install', [('#free-kit-signup', 'Free package'), ('docs/install.html', 'Install &amp; verify')]),
    ]
    cs = []
    for name, links in cols:
        def lk(h):
            # same-page anchors, mailto and external URLs stay as written; site paths are prefixed by page depth
            return h if h.startswith(('#', 'http', 'mailto:')) else p + h
        cs.append('<div><h4>%s</h4>%s</div>' % (name, ''.join('<a href="%s"%s>%s</a>' % (lk(h), ' data-cookie-settings' if h == '#' else '', t) for h, t in links)))
    return ('<footer class="footer" data-aa-global>\n'
            '  <div class="container aa-foot-brand">%s<p>Build-time guardrails for AI-written C#/.NET.</p></div>\n'
            '  <div class="container foot-cols">%s</div>\n'
            '  <div class="container foot-bottom">\n'
            '    <span>&copy; <span id="year">2026</span> Agentic Architect. Build-time guardrails for C#/.NET</span>\n'
            '    <span>Free package on NuGet.org \u00b7 Paid package one-time</span>\n'
            '    <span>Published by Agentic Architect \u00b7 Last reviewed 19 December 2026</span>\n'
            '  </div>\n'
            '</footer>') % (BRAND, ''.join(cs))

def sticky_html(p):
    return ('<a id="stickyCTA" class="sticky-cta" href="%s#pricing" aria-label="See both packages">'
            '<span class="sticky-text">Free package on NuGet.org \u00b7 Paid package one-time</span>'
            '<span class="sticky-arrow">Packages from free \u2193</span></a>') % p

HDR_RE = re.compile(r'<header class="(?:nav nav-skip-inject|nav|trust-header|legal-header)(?: aa-global)?">[\s\S]*?</header>')
FOOT_RE = re.compile(r'<footer class="[^"]*"[^>]*>[\s\S]*?</footer>')
STICKY_RE = re.compile(r'<a id="stickyCTA"[\s\S]*?</a>')

# AA#226: Cloudflare Web Analytics. agentic-architect.dev is a DNS-only CNAME to Azure SWA,
# so Cloudflare never proxies the request and automatic setup cannot inject the beacon.
# The manual snippet goes once in every page head, just before </head>.
CF_BEACON = ("<!-- Cloudflare Web Analytics -->"
             "<script type='module' src='https://static.cloudflareinsights.com/beacon.min.js' "
             "data-cf-beacon='{\"token\": \"fc1af782db854e1da82058d1582557f9\"}'></script>"
             "<!-- End Cloudflare Web Analytics -->")
BEACON_RE = re.compile(r"[ \t]*<!-- Cloudflare Web Analytics -->.*?<!-- End Cloudflare Web Analytics -->[ \t]*\n?", re.S)
BEACON_SCRIPT_RE = re.compile(r"[ \t]*<script[^>]*data-cf-beacon=[^>]*></script>[ \t]*\n?", re.S)

def put_beacon(t):
    # idempotent: strip any existing beacon (comment-wrapped or bare), then insert one copy
    t = BEACON_RE.sub('', t)
    t = BEACON_SCRIPT_RE.sub('', t)
    i = t.find('</head>')
    if i < 0:
        return t
    if i > 0 and t[i - 1] != '\n':
        return t[:i] + '\n' + CF_BEACON + '\n' + t[i:]
    return t[:i] + CF_BEACON + '\n' + t[i:]

files = sorted(f.replace(chr(92), '/') for f in glob.glob('**/*.html', recursive=True) if not f.replace(chr(92), '/').startswith(('tools/', 'node_modules/')))
report = []
for rel in files:
    if rel == 'google155117aeb0b20527.html':
        continue
    t = open(rel, encoding='utf-8').read()
    orig = t
    p = prefix_for(rel)
    cur = cur_for(rel)
    hdr = header_html(p, cur)
    ftr = footer_html(p)
    stk = sticky_html(p)
    nh = len(HDR_RE.findall(t))
    if nh:
        t = HDR_RE.sub(lambda m: hdr, t, count=nh)
    elif rel in ('404.html', 'stack.html'):
        m = re.search(r'<body[^>]*>', t)
        if m: t = t[:m.end()] + '\n' + hdr + t[m.end():]
    nf = len(FOOT_RE.findall(t))
    if nf:
        t = FOOT_RE.sub(lambda m: ftr, t, count=nf)
    elif rel in ('404.html', 'stack.html'):
        t = t.replace('</body>', ftr + '\n</body>', 1)
    if STICKY_RE.search(t):
        t = STICKY_RE.sub(lambda m: stk, t, count=1)
    elif '<body' in t:
        idx = t.rfind('</body>')
        if idx >= 0:
            t = t[:idx] + stk + '\n' + t[idx:]
    if '</head>' in t:
        t = put_beacon(t)
    if t != orig:
        with open(rel, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(t)
    report.append((rel, nh, nf))
print('pages changed:', sum(1 for r in report if True), 'total html:', len(report))
print('no-header pages left:', [r[0] for r in report if r[1] == 0])
print('no-footer pages left:', [r[0] for r in report if r[2] == 0])

# ---------- CSS ----------
CSS_MARK = '/* ===== AA A2 global chrome (DESIGN.md section 4) ===== */'
CSS = CSS_MARK + r'''
header.nav.aa-global{position:sticky;top:0;z-index:1000;display:block;height:61px;padding:0;background:#fff;border-bottom:1px solid #d7dce4;backdrop-filter:none;-webkit-backdrop-filter:none;--nav-h:60px}
@media (min-width:1024px){header.nav.aa-global{top:-40px;height:111px;--nav-h:70px}}
.aa-topbar{display:none}
@media (min-width:1024px){.aa-topbar{display:block;height:40px;background:#0b0e13}}
.aa-topbar-inner{display:flex;align-items:center;justify-content:center;height:40px;padding:0 24px;max-width:var(--maxw);margin:0 auto}
.aa-topbar-group{display:flex;align-items:center;gap:28px}
.aa-topbar a{font-size:12px;line-height:16px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:#fff;text-decoration:none}
.aa-topbar a:hover,.aa-topbar a[aria-current="page"]{color:#8fb0ff}
.aa-navbar{height:60px;background:#fff}
@media (min-width:1024px){.aa-navbar{height:70px}}
header.nav.aa-global .nav-inner{display:flex;align-items:center;justify-content:flex-start;height:100%;padding:0 24px;gap:0;max-width:var(--maxw);margin:0 auto}
header.nav.aa-global .brand{margin-right:auto;display:flex;align-items:center;gap:0;text-decoration:none}
header.nav.aa-global .brand .brand-mono{font-size:18px;line-height:24px;font-weight:500;color:#12161c}
header.nav.aa-global .brand .brand-bracket{color:#3566ee}
@media (max-width:720px){header.nav.aa-global .brand .brand-mono{font-size:16px}}
header.nav.aa-global .nav-links{display:none}
@media (min-width:1024px){header.nav.aa-global .nav-links{display:flex;align-items:center;gap:28px}}
@media (min-width:1024px) and (max-width:1199px){header.nav.aa-global .nav-links{gap:24px}}
header.nav.aa-global .nav-links > a{font-size:16px;line-height:24px;font-weight:500;color:#12161c;text-decoration:none}
header.nav.aa-global .nav-links > a:hover,header.nav.aa-global .nav-links > a[aria-current="page"]{color:#2a55d4}
.aa-docs{position:relative}
.aa-docs-btn{display:inline-flex;align-items:center;gap:4px;background:none;border:0;padding:0;font:inherit;font-size:16px;line-height:24px;font-weight:500;color:#12161c;cursor:pointer}
.aa-docs-btn:hover,.aa-docs-btn[aria-current="true"],.aa-docs-btn[aria-expanded="true"]{color:#2a55d4}
.aa-chev{font-size:12px;line-height:1;display:inline-block;transition:transform .15s ease}
.aa-docs.open .aa-chev,.aa-docs:hover .aa-chev{transform:rotate(180deg)}
.aa-docs-menu{display:none;position:absolute;top:calc(100% + 8px);left:0;width:260px;background:#fff;border:1px solid #d7dce4;border-radius:8px;box-shadow:var(--shadow-1);padding:8px;z-index:1001}
.aa-docs:hover .aa-docs-menu,.aa-docs:focus-within .aa-docs-menu,.aa-docs.open .aa-docs-menu{display:block}
.aa-docs-menu a{display:block;font-size:14px;line-height:20px;font-weight:500;color:#12161c;padding:10px 12px;border-radius:4px;text-decoration:none}
.aa-docs-menu a:hover{background:#f5f7fa;color:#2a55d4}
.aa-docs-menu a[aria-current="page"]{color:#2a55d4;font-weight:700}
header.nav.aa-global .nav-ctas{margin-left:28px;display:flex;align-items:center}
header.nav.aa-global .nav-cta-free{height:50px;display:inline-flex;align-items:center;padding:0 18px;font-size:15px;line-height:20px;font-weight:700;border-radius:8px;border:2px solid #d7dce4;color:#12161c;background:#fff;text-decoration:none;margin-right:10px}
header.nav.aa-global .nav-cta-free:hover{border-color:#12161c;background:#f5f7fa;color:#12161c}
header.nav.aa-global .nav-cta-buy{height:50px;display:inline-flex;align-items:center;padding:0 20px;font-size:15px;line-height:20px;font-weight:700;border-radius:8px}
header.nav.aa-global .nav-toggle{display:none}
.aa-mobile-meta{display:none}
.aa-mobile-ctas{display:none}
@media (max-width:1023px){
  header.nav.aa-global .nav-inner{padding:0 16px}
  header.nav.aa-global .nav-toggle{display:flex;width:44px;height:44px;margin-left:8px;color:#12161c;background:#fff;border:1px solid #d7dce4}
  header.nav.aa-global .nav-ctas{margin-left:0}
  header.nav.aa-global .nav-links.open{display:flex;flex-direction:column;align-items:stretch;gap:0;position:absolute;left:0;right:0;top:100%;background:#fff;border-bottom:1px solid #d7dce4;padding:8px 24px 24px;max-height:calc(100vh - 61px);overflow-y:auto;z-index:1000;box-shadow:var(--shadow-1)}
  header.nav.aa-global .nav-links.open > a{font-size:16px;line-height:24px;font-weight:600;color:#12161c;padding:12px 0;border-bottom:1px solid #d7dce4;text-decoration:none}
  .aa-docs{position:static}
  .aa-docs-btn{width:100%;justify-content:space-between;padding:12px 0;font-size:16px;line-height:24px;font-weight:600;border-bottom:1px solid #d7dce4}
  .aa-chev{display:none}
  .aa-docs-menu{display:block;position:static;width:auto;border:0;box-shadow:none;padding:0 0 0 16px;background:none}
  .aa-docs-menu a{font-size:14px;line-height:20px;font-weight:500;padding:8px 0}
  .aa-mobile-meta{display:grid;grid-template-columns:1fr 1fr;gap:0 24px;margin-top:8px}
  .aa-mobile-meta a{font-size:14px;line-height:20px;font-weight:500;color:#3a4350;padding:10px 0;text-decoration:none}
  header.nav.aa-global .nav-links.open .aa-mobile-ctas{display:flex;flex-direction:column;gap:12px;padding:16px 0 4px}
  header.nav.aa-global .nav-links.open .aa-mobile-ctas a{display:flex;align-items:center;justify-content:center;height:48px;border-radius:8px;font-size:16px;line-height:22px;font-weight:700;text-decoration:none}
  header.nav.aa-global .aa-mobile-ctas .nav-cta-buy{background:#3566ee;color:#fff}
  header.nav.aa-global .aa-mobile-ctas .nav-cta-free{background:#fff;color:#12161c;border:2px solid #d7dce4}
}
@media (max-width:1023px) and (min-width:721px){header.nav.aa-global .nav-cta-buy{height:40px;padding:0 14px}}
@media (max-width:720px){header.nav.aa-global .nav-ctas{display:none}}
footer.footer[data-aa-global]{background:#0b0e13;color:#dbe0e7;border-top:0;padding:48px 0 64px}
.aa-foot-brand{display:flex;flex-direction:column;align-items:center;gap:8px;text-align:center;padding:0 24px 40px}
.aa-foot-brand .brand-mono{font-size:20px;line-height:28px;font-weight:500;color:#fff}
.aa-foot-brand .brand-bracket{color:#8fb0ff}
.aa-foot-brand p{font-size:15px;line-height:24px;color:#dbe0e7;margin:0;max-width:none}
.footer[data-aa-global] .foot-cols{display:grid;grid-template-columns:repeat(4,1fr);gap:32px;padding:0 24px}
.footer[data-aa-global] .foot-cols > div{border-top:2px solid #3566ee;padding-top:16px}
.footer[data-aa-global] .foot-cols h4{font-size:15px;line-height:24px;font-weight:700;color:#fff;margin:0 0 12px}
.footer[data-aa-global] .foot-cols a{display:block;font-size:14px;line-height:20px;color:#a4aebb;padding:4px 0;text-decoration:none}
.footer[data-aa-global] .foot-cols a:hover{color:#fff;text-decoration:underline}
.footer[data-aa-global] .foot-bottom{border-top:1px solid #2b3340;margin-top:32px;padding:24px 24px 0;font-size:13px;line-height:20px;color:#a4aebb;display:flex;flex-wrap:wrap;justify-content:space-between;gap:10px}
@media (max-width:820px){.footer[data-aa-global] .foot-cols{grid-template-columns:1fr 1fr}}
#stickyCTA.sticky-cta{left:0;right:0;bottom:0;max-width:none;height:40px;padding:0 16px;border-radius:0;background:#f4b740;color:#12161c;font-size:14px;line-height:20px;font-weight:600;display:flex;align-items:center;justify-content:center;gap:16px;box-shadow:none;z-index:60}
#stickyCTA.sticky-cta.visible{transform:none}
#stickyCTA.sticky-cta:hover{transform:none;box-shadow:none}
#stickyCTA .sticky-text{white-space:nowrap}
#stickyCTA .sticky-arrow{display:inline-flex;align-items:center;height:28px;padding:0 14px;border-radius:999px;background:#12161c;color:#fff;font-size:13px;line-height:18px;font-weight:700;white-space:nowrap;text-decoration:none}
#stickyCTA .sticky-arrow:hover{background:#2146b4}
@media (max-width:720px){#stickyCTA .sticky-text{display:none}}
.modal-backdrop{background:rgba(11,14,19,.72)}
.modal-card{background:#fff;color:#12161c;max-width:520px;padding:32px;border-radius:12px;border-top:6px solid #3566ee;box-shadow:var(--shadow-1)}
.modal-card h3{color:#12161c;font-size:24px;line-height:32px;font-weight:800}
.modal-eyebrow{color:#2a55d4}
.modal-list{color:#3a4350;font-size:15px;line-height:24px;gap:8px}
.modal-close{color:#5a6473;width:44px;height:44px}
.modal-close:hover{color:#12161c}
.modal-dismiss{color:#5a6473}
@media (max-width:720px){.modal-card{padding:24px}}
'''
css = open('styles.css', encoding='utf-8').read()
if CSS_MARK in css:
    css = css[:css.index(CSS_MARK)] + CSS
else:
    css = css.rstrip('\n') + '\n\n' + CSS
open('styles.css', 'w', encoding='utf-8', newline='\n').write(css)
print('styles.css', len(css))

# ---------- script.js ----------
js = open('script.js', encoding='utf-8').read()
if 'aa-global static header' not in js:
    js = js.replace("  const mountSiteNav = () => {\n    const header = document.querySelector('header.nav');\n",
                    "  const mountSiteNav = () => {\n    const header = document.querySelector('header.nav');\n    if (header && header.classList.contains('aa-global')) return; /* aa-global static header */\n", 1)
if 'aa-global static footer' not in js:
    js = js.replace("  const mountFooterTrustLinks = () => {\n",
                    "  const mountFooterTrustLinks = () => {\n    if (document.querySelector('footer.footer[data-aa-global]')) return; /* aa-global static footer */\n", 1)
DOCS_JS = '''  /* ---------- A2 docs menu (aa-global) ---------- */
  document.querySelectorAll('.aa-docs').forEach((wrap) => {
    const btn = wrap.querySelector('.aa-docs-btn');
    if (!btn) return;
    const setOpen = (open) => { wrap.classList.toggle('open', open); btn.setAttribute('aria-expanded', open ? 'true' : 'false'); };
    btn.addEventListener('click', (e) => { e.preventDefault(); setOpen(!wrap.classList.contains('open')); });
    wrap.addEventListener('keydown', (e) => { if (e.key === 'Escape') { setOpen(false); btn.focus(); } });
    document.addEventListener('click', (e) => { if (!wrap.contains(e.target)) setOpen(false); });
  });

  /* ---------- Sticky CTA visibility ---------- */'''
if 'A2 docs menu (aa-global)' not in js:
    js = js.replace('  /* ---------- Sticky CTA visibility ---------- */', DOCS_JS, 1)
open('script.js', 'w', encoding='utf-8', newline='\n').write(js)
print('script.js', len(js), 'mountSiteNav guard:', 'aa-global static header' in js, 'footer guard:', 'aa-global static footer' in js, 'docs menu:', 'A2 docs menu (aa-global)' in js)
