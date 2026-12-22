/* =========================================================
   Agentic Architect — Marketing site interactions
   - Sticky CTA visibility after hero
   - Scroll reveals
   - Exit-intent modal (desktop) / scroll-tail trigger (mobile)
   - Current year stamp
   ========================================================= */

(() => {
  'use strict';

  /* ---------- Cookie consent (site-wide, injected once) ----------
     EEA/UK/CH visitors get Google's certified CMP (TCF v2.2, loaded by adsbygoogle.js),
     which owns Google consent mode there; our banner must stay hidden and silent for them.
     Everyone else gets our banner. */
  /* Only pages that actually carry a marketing tag have anything to consent to.
     Trust and utility pages ship no Microsoft UET, no Google Ads consent defaults and no
     AdSense/gtag loader, so the banner, the footer "Cookie settings" link and every
     gtag/UET push must stay dormant there. The signal is read from the emitted markup
     rather than a hand-added attribute, so it cannot drift from what the generator wrote.

     Load-bearing: the marketing tags are static markup in the page head and this file is
     loaded with defer, so they are already parsed when this runs. Keep it deferred. As a
     blocking script in the head it would run before those tags exist, return false on the
     30 pages that do carry one, and silently switch the consent engine off site-wide. */
  const hasMarketingHead = () => !!document.querySelector(
    'script[src*="uet-head.js"], script[src*="google-ads-head.js"], script[src*="adsbygoogle.js"]'
  );

  const COOKIE_KEY = 'aa_cookie_consent_v1';
  const PREFS_KEY = 'aa_cookie_prefs_v1';
  const REGIME_KEY = 'aa_consent_regime_v1';
  const TCF_DECIDE_MS = 2500;
  const TCF_VENDOR_GOOGLE = 755;
  const TCF_VENDOR_MICROSOFT = 1126;

  const GOOGLE_ADS_ID = 'AW-18295180192';

  /* 'tcf' = Google's CMP applies, 'site' = our banner; null until known */
  let consentRegime = null;

  const lsGet = (key) => {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  };
  const lsSet = (key, value) => {
    try { localStorage.setItem(key, value); } catch (_) { /* storage blocked */ }
  };

  const pushUetConsent = (granted) => {
    window.uetq = window.uetq || [];
    window.uetq.push('consent', 'update', { ad_storage: granted ? 'granted' : 'denied' });
  };

  const loadGoogleAdsTag = () => {
    if (window.__aaGoogleAdsLoaded) return;
    window.__aaGoogleAdsLoaded = true;
    const s = document.createElement('script');
    s.async = true;
    s.src = `https://www.googletagmanager.com/gtag/js?id=${GOOGLE_ADS_ID}`;
    s.onload = () => {
      gtag('js', new Date());
      gtag('config', GOOGLE_ADS_ID);
      document.dispatchEvent(new CustomEvent('aa:google-ads-ready'));
    };
    document.head.appendChild(s);
  };

  const pushGoogleConsent = (prefs) => {
    window.gtag = window.gtag || function gtagStub() {
      window.dataLayer = window.dataLayer || [];
      window.dataLayer.push(arguments);
    };
    const ads = prefs.marketing ? 'granted' : 'denied';
    gtag('consent', 'update', {
      ad_storage: ads,
      ad_user_data: ads,
      ad_personalization: ads,
      analytics_storage: prefs.analytics ? 'granted' : 'denied',
    });
    if (prefs.marketing) loadGoogleAdsTag();
  };

  const announceConsent = (choice, prefs) => {
    window.__aaMarketingGranted = !!prefs.marketing;
    document.dispatchEvent(new CustomEvent('aa:cookie-consent', { detail: { choice, prefs } }));
  };

  const syncSiteConsent = (prefs) => {
    pushUetConsent(!!prefs.marketing);
    pushGoogleConsent(prefs);
    window.__aaMarketingGranted = !!prefs.marketing;
  };

  const sitePrefix = () => {
    const path = window.location.pathname;
    const marker = '/agentic-architect/';
    const idx = path.indexOf(marker);
    const rest = idx >= 0 ? path.slice(idx + marker.length) : path.replace(/^\//, '');
    const depth = (rest.match(/\//g) || []).length;
    return depth ? '../'.repeat(depth) : '';
  };

  const readPrefs = () => {
    try {
      const raw = localStorage.getItem(PREFS_KEY);
      if (raw) return JSON.parse(raw);
    } catch (_) { /* ignore corrupt prefs */ }
    return { analytics: true, marketing: true };
  };

  const writePrefs = (prefs) => {
    lsSet(PREFS_KEY, JSON.stringify(prefs));
  };

  const applyConsent = (choice, prefs) => {
    lsSet(COOKIE_KEY, choice);
    const resolved = prefs || readPrefs();
    if (prefs) writePrefs(prefs);
    document.documentElement.classList.add('cookie-consent-set');
    syncSiteConsent(resolved);
    announceConsent(choice, resolved);
  };

  const hideBar = (bar) => {
    bar.classList.add('is-hidden');
    bar.setAttribute('aria-hidden', 'true');
  };

  const prefix = sitePrefix();
  const privacyHref = `${prefix}privacy-policy.html`;
  const thirdPartyHref = `${prefix}index.html#faq`;

  const infoIcon = '<svg class="cookie-consent-icon" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd"/></svg>';

  const mountCookieConsent = () => {
    const existing = document.getElementById('cookie-consent');
    if (existing) return existing;

    const bar = document.createElement('div');
    bar.id = 'cookie-consent';
    bar.setAttribute('role', 'region');
    bar.setAttribute('aria-label', 'Cookie consent');
    bar.innerHTML = `
      <div class="cookie-consent-inner">
        ${infoIcon}
        <div class="cookie-consent-body">
          <p class="cookie-consent-text">
            We use optional cookies for newsletter forms (MailerLite), ad measurement, and personalised ads. Our analytics (GoatCounter) is cookie-free.
            You can accept, reject, or manage preferences.
            See our <a href="${privacyHref}">Privacy statement</a> and
            <a href="${thirdPartyHref}">Third-party cookies</a>.
          </p>
          <div class="cookie-consent-actions">
            <button type="button" class="cookie-consent-btn cookie-consent-btn--accept" data-cookie-action="accept">Accept</button>
            <button type="button" class="cookie-consent-btn cookie-consent-btn--reject" data-cookie-action="reject">Reject</button>
            <button type="button" class="cookie-consent-btn cookie-consent-btn--manage" data-cookie-action="manage" aria-expanded="false" aria-controls="cookie-consent-panel">Manage cookies</button>
          </div>
          <div class="cookie-consent-panel" id="cookie-consent-panel">
            <div class="cookie-pref-row">
              <div class="cookie-pref-info">
                <strong>Essential</strong>
                <span>Required for the site to work. Always on.</span>
              </div>
              <label class="cookie-pref-toggle" aria-label="Essential cookies, always on">
                <input type="checkbox" checked disabled>
                <span class="cookie-pref-slider"></span>
              </label>
            </div>
            <div class="cookie-pref-row">
              <div class="cookie-pref-info">
                <strong>Analytics</strong>
                <span>Lets Google tags use analytics storage. GoatCounter is cookie-free and not affected.</span>
              </div>
              <label class="cookie-pref-toggle" aria-label="Analytics cookies">
                <input type="checkbox" id="cookie-pref-analytics" checked>
                <span class="cookie-pref-slider"></span>
              </label>
            </div>
            <div class="cookie-pref-row">
              <div class="cookie-pref-info">
                <strong>Marketing</strong>
                <span>MailerLite signup forms, Microsoft Ads, Google Ads conversion tracking, and personalised Google AdSense ads.</span>
              </div>
              <label class="cookie-pref-toggle" aria-label="Marketing cookies">
                <input type="checkbox" id="cookie-pref-marketing" checked>
                <span class="cookie-pref-slider"></span>
              </label>
            </div>
            <div class="cookie-consent-panel-actions">
              <button type="button" class="cookie-consent-btn cookie-consent-btn--accept" data-cookie-action="save-prefs">Save preferences</button>
              <button type="button" class="cookie-consent-btn cookie-consent-btn--reject" data-cookie-action="cancel-manage">Cancel</button>
            </div>
          </div>
        </div>
      </div>`;

    const insertTarget = document.body.firstChild;
    if (insertTarget) document.body.insertBefore(bar, insertTarget);
    else document.body.appendChild(bar);

    const manageBtn = bar.querySelector('[data-cookie-action="manage"]');
    const analyticsInput = bar.querySelector('#cookie-pref-analytics');
    const marketingInput = bar.querySelector('#cookie-pref-marketing');

    const openManage = () => {
      const prefs = readPrefs();
      analyticsInput.checked = !!prefs.analytics;
      marketingInput.checked = !!prefs.marketing;
      bar.classList.add('is-managing');
      manageBtn.setAttribute('aria-expanded', 'true');
    };

    const closeManage = () => {
      bar.classList.remove('is-managing');
      manageBtn.setAttribute('aria-expanded', 'false');
    };

    bar.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-cookie-action]');
      if (!btn) return;

      const action = btn.getAttribute('data-cookie-action');
      if (action === 'accept') {
        applyConsent('accepted', { analytics: true, marketing: true });
        hideBar(bar);
        return;
      }
      if (action === 'reject') {
        applyConsent('rejected', { analytics: false, marketing: false });
        hideBar(bar);
        return;
      }
      if (action === 'manage') {
        openManage();
        return;
      }
      if (action === 'save-prefs') {
        const prefs = {
          analytics: analyticsInput.checked,
          marketing: marketingInput.checked,
        };
        applyConsent('managed', prefs);
        hideBar(bar);
        return;
      }
      if (action === 'cancel-manage') closeManage();
    });

    return bar;
  };

  const enterSiteRegime = () => {
    if (consentRegime) return;
    consentRegime = 'site';
    lsSet(REGIME_KEY, 'site');
    if (lsGet(COOKIE_KEY)) {
      document.documentElement.classList.add('cookie-consent-set');
      syncSiteConsent(readPrefs());
    } else {
      mountCookieConsent();
    }
  };

  const enterTcfRegime = () => {
    if (consentRegime === 'tcf') return;
    consentRegime = 'tcf';
    lsSet(REGIME_KEY, 'tcf');
    window.__aaMarketingGranted = false;
    document.documentElement.classList.add('cookie-consent-set');
    const bar = document.getElementById('cookie-consent');
    if (bar) bar.remove();
  };

  const tcfAllows = (tcData, vendorId) => !!(
    tcData.purpose && tcData.purpose.consents && tcData.purpose.consents[1]
    && tcData.vendor && tcData.vendor.consents && tcData.vendor.consents[vendorId]
  );

  /* Google consent mode is updated by Google's CMP itself; we only map the non-Google tags. */
  const onTcfData = (tcData, success) => {
    if (!success || !tcData) return;
    if (tcData.gdprApplies === false) {
      enterSiteRegime();
      return;
    }
    if (tcData.gdprApplies !== true) return;
    enterTcfRegime();
    if (tcData.eventStatus !== 'tcloaded' && tcData.eventStatus !== 'useractioncomplete') return;
    const marketing = tcfAllows(tcData, TCF_VENDOR_GOOGLE);
    pushUetConsent(tcfAllows(tcData, TCF_VENDOR_MICROSOFT));
    if (marketing) loadGoogleAdsTag();
    announceConsent('tcf', { analytics: true, marketing });
  };

  let tcfListening = false;
  const listenToTcf = () => {
    if (tcfListening || typeof window.__tcfapi !== 'function') return;
    tcfListening = true;
    window.__tcfapi('addEventListener', 2, onTcfData);
  };

  /* Page-level guard (#29): with no marketing head there is nothing to consent to, so the
     consent engine never boots. mountSiteNav() and mountFooterTrustLinks() below stay
     unconditional - the nav is why script.js is on these pages at all. */
  const consentApplies = hasMarketingHead();

  if (consentApplies) {
    window.googlefc = window.googlefc || {};
    window.googlefc.callbackQueue = window.googlefc.callbackQueue || [];
    window.googlefc.callbackQueue.push({ CONSENT_API_READY: listenToTcf });
    listenToTcf();

    /* Returning non-CMP visitors keep their choice without waiting; others wait for the CMP verdict
       so EEA/UK/CH visitors never see our banner flash before Google's message. */
    if (lsGet(COOKIE_KEY) && lsGet(REGIME_KEY) === 'site') enterSiteRegime();
    setTimeout(enterSiteRegime, TCF_DECIDE_MS);
  }

  const openCookieSettings = () => {
    if (consentRegime === 'tcf') {
      window.googlefc.callbackQueue.push({ CONSENT_DATA_READY: () => window.googlefc.showRevocationMessage() });
      return;
    }
    if (!consentRegime) enterSiteRegime();
    if (consentRegime !== 'site') return;
    const bar = mountCookieConsent();
    bar.classList.remove('is-hidden');
    bar.removeAttribute('aria-hidden');
    bar.querySelector('[data-cookie-action="manage"]').click();
  };

  const mountCookieSettingsLink = () => {
    const footer = document.querySelector('footer.footer, footer.legal-footer');
    if (!footer || footer.querySelector('[data-cookie-settings]')) return;
    const link = document.createElement('a');
    link.href = '#';
    link.setAttribute('data-cookie-settings', '');
    link.textContent = 'Cookie settings';
    if (footer.classList.contains('legal-footer')) {
      const row = footer.querySelector('p');
      if (row) row.append(' \u00b7 ', link);
      return;
    }
    const privacyLink = footer.querySelector('a[href$="privacy-policy.html"]');
    if (privacyLink) privacyLink.after(link);
  };

  if (consentApplies) {
    document.addEventListener('click', (e) => {
      const trigger = e.target.closest && e.target.closest('[data-cookie-settings]');
      if (!trigger) return;
      e.preventDefault();
      openCookieSettings();
    });
    mountCookieSettingsLink();
  }

  /* ---------- Year stamp ---------- */
  const yearEl = document.getElementById('year');
  if (yearEl) yearEl.textContent = new Date().getFullYear();

  /* ---------- Shared site nav (links + CTAs + hamburger) ---------- */

  const BRAND_MARK =
    '<span class="brand-mono" aria-hidden="true">' +
    '<span class="brand-bracket">[</span>' +
    '<span class="brand-name brand-full">agentic-architect</span>' +
    '<span class="brand-name brand-short">aa</span>' +
    '<span class="brand-bracket">]</span>' +
    '</span>';

  const getNavContext = () => {
    const path = window.location.pathname.replace(/\\/g, '/');
    const inBlog = /\/blog(\/|$)/.test(path);
    const inHardware = /\/hardware(\/|$)/.test(path);
    const inLearn = /\/learn(\/|$)/.test(path);
    const atRoot = path === '/' || path === '/index.html';
    const prefix = sitePrefix();
    const onAbout = /\/about\.html$/.test(path);
    const onContact = /\/contact\.html$/.test(path);

    let section = 'root';
    if (inBlog) section = 'blog';
    else if (inHardware) section = 'hardware';
    else if (inLearn) section = 'learn';
    else if (onAbout) section = 'about';
    else if (onContact) section = 'contact';

    const rootish = sitePrefix() || '/';
    const hash = (id) => (atRoot ? `#${id}` : `${rootish}#${id}`);

    return {
      section,
      prefix,
      brandHref: atRoot ? '#top' : rootish,
      freeKitHref: atRoot ? '#free-kit-signup' : `${rootish}#free-kit-signup`,
      blogHref: section === 'root' ? 'blog/' : `${prefix}blog/`,
      hardwareHref: section === 'root' ? 'hardware/' : inHardware ? './' : `${prefix}hardware/`,
      learnHref: section === 'root' ? 'learn/' : inLearn ? './' : `${prefix}learn/`,
      aboutHref: `${prefix}about.html`,
      contactHref: `${prefix}contact.html`,
      hash,
    };
  };

  const mountSiteNav = () => {
    const header = document.querySelector('header.nav');
    if (header && header.classList.contains('aa-global')) return; /* aa-global static header */
    if (!header || header.classList.contains('nav-skip-inject')) return;

    const mount = header.querySelector('[data-site-nav]') || header.querySelector('.nav-inner');
    if (!mount) return;

    const ctx = getNavContext();
    const link = (href, label, current) =>
      `<a href="${href}"${current ? ' aria-current="page"' : ''}>${label}</a>`;

    const links = [
      link(ctx.hash('pricing'), 'Pricing', false),
      link(ctx.blogHref, 'Blog', ctx.section === 'blog'),
    ].join('\n        ');

    mount.innerHTML =
      `<a href="${ctx.brandHref}" class="brand" aria-label="Agentic Architect home">` +
      BRAND_MARK + '</a>' +
      `<nav id="navMenu" class="nav-links nav-links-panel" aria-label="Primary">
        ${links}
      </nav>` +
      `<div class="nav-ctas">
        <a href="${ctx.hash('pricing')}" class="btn btn-primary btn-sm nav-cta-buy">Buy for \u00a339</a>
      </div>` +
      '<button type="button" class="nav-toggle" aria-expanded="false" aria-controls="navMenu" aria-label="Open menu">' +
      '<span class="nav-toggle-icon" aria-hidden="true"><span></span><span></span><span></span></span></button>';
  };

  /* ---------- Trust links in the shared footer (About / Contact) ---------- */
  const mountFooterTrustLinks = () => {
    if (document.querySelector('footer.footer[data-aa-global]')) return; /* aa-global static footer */
    const footer = document.querySelector('footer.footer');
    if (!footer) return;
    const cols = footer.querySelector('.foot-cols');
    if (!cols) return;
    const { prefix } = getNavContext();
    const scriptEl = document.querySelector('script[src$="script.js"]');
    const base = scriptEl ? scriptEl.getAttribute('src').replace(/script\.js$/, '') : prefix;
    /* #174: the bar is brand + Pricing + Blog + Buy for £39 on every page, so each page's
       Product column keeps Hardware, Quick Fixes and Guides reachable. */
    const product = Array.from(cols.querySelectorAll('div')).find(
      (col) => (col.querySelector('h4') || {}).textContent === 'Product'
    );
    if (product && !product.querySelector('a[href$="hardware/"]')) {
      const hardware = document.createElement('a');
      hardware.href = base + 'hardware/';
      hardware.textContent = 'Hardware';
      const fixes = document.createElement('a');
      fixes.href = base + 'learn/';
      fixes.textContent = 'Quick Fixes';
      const guides = document.createElement('a');
      guides.href = base + 'index.html#resources';
      guides.textContent = 'Guides';
      product.append(hardware, fixes, guides);
    }
    /* #319: the buyer FAQ is a page, so the footer FAQ link points at it. */
    const faqLink = cols.querySelector('a[href$="#faq"]');
    if (faqLink) faqLink.setAttribute('href', base + 'faq.html');
    /* #320: the changelog page sits next to FAQ in the footer Product column. */
    const faqAnchor = product ? product.querySelector('a[href$="faq.html"]') : null;
    if (faqAnchor && !product.querySelector('a[href$="changelog.html"]')) {
      const changelog = document.createElement('a');
      changelog.href = base + 'changelog.html';
      changelog.textContent = 'Changelog';
      faqAnchor.after(changelog);
    }
    const support = Array.from(cols.querySelectorAll('div')).find(
      (col) => (col.querySelector('h4') || {}).textContent === 'Support'
    );
    if (!support || support.querySelector('a[href$="about.html"]')) return;
    const about = document.createElement('a');
    about.href = prefix + 'about.html';
    about.textContent = 'About';
    const contact = document.createElement('a');
    contact.href = prefix + 'contact.html';
    contact.textContent = 'Contact';
    const first = support.querySelector('a');
    if (first) first.before(about, contact);
    else support.append(about, contact);
  };

  mountSiteNav();
  mountFooterTrustLinks();

  /* ---------- Mobile nav (overlay panel + auto-close) ---------- */
  const navToggle = document.querySelector('.nav-toggle');
  const navPanel = document.querySelector('.nav-links-panel');
  if (navToggle && navPanel) {
    let backdrop = document.querySelector('.nav-backdrop');
    if (!backdrop) {
      backdrop = document.createElement('div');
      backdrop.className = 'nav-backdrop';
      backdrop.setAttribute('aria-hidden', 'true');
      document.body.appendChild(backdrop);
    }

    const closeNav = () => {
      navToggle.setAttribute('aria-expanded', 'false');
      navToggle.setAttribute('aria-label', 'Open menu');
      navPanel.classList.remove('open');
      backdrop.classList.remove('open');
      document.body.classList.remove('nav-open');
    };
    const openNav = () => {
      navToggle.setAttribute('aria-expanded', 'true');
      navToggle.setAttribute('aria-label', 'Close menu');
      navPanel.classList.add('open');
      backdrop.classList.add('open');
      document.body.classList.add('nav-open');
    };

    navToggle.addEventListener('click', () => {
      const isOpen = navToggle.getAttribute('aria-expanded') === 'true';
      if (isOpen) closeNav();
      else openNav();
    });

    backdrop.addEventListener('click', closeNav);

    navPanel.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', () => closeNav());
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && navPanel.classList.contains('open')) closeNav();
    });

    const desktopMQ = window.matchMedia('(min-width: 821px)');
    const onDesktop = (e) => { if (e.matches) closeNav(); };
    if (desktopMQ.addEventListener) desktopMQ.addEventListener('change', onDesktop);
    else desktopMQ.addListener(onDesktop);
  }

  /* ---------- Hash scroll: align section title just under sticky nav ---------- */
  const ANCHOR_GAP_PX = 12;

  const prefersReducedMotion = () =>
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const samePageHash = (anchor) => {
    if (!anchor || !anchor.getAttribute) return null;
    const href = anchor.getAttribute('href');
    if (!href || href.indexOf('#') === -1) return null;
    let url;
    try {
      url = new URL(anchor.href, window.location.href);
    } catch (_) {
      return null;
    }
    const norm = (p) => {
      let s = (p || '/').replace(/\\/g, '/');
      if (s.endsWith('/index.html')) s = s.slice(0, -10) || '/';
      if (s.length > 1 && s.endsWith('/')) s = s.slice(0, -1);
      return s || '/';
    };
    if (norm(url.pathname) !== norm(window.location.pathname)) return null;
    if (!url.hash || url.hash === '#') return null;
    return url.hash;
  };

  const headingForHash = (hash) => {
    const id = (hash || '').replace(/^#/, '');
    if (!id) return null;
    const section = document.getElementById(id);
    if (!section) return null;
    return (
      section.querySelector('.section-head h2') ||
      section.querySelector('h2') ||
      section.querySelector('.section-head') ||
      section
    );
  };

  const scrollToHash = (hash, behavior) => {
    const heading = headingForHash(hash);
    if (!heading) return false;
    // Settle reveal transforms before measuring. .reveal uses translateY(14px)
    // with a 0.5s transition — disable transition so layout is final immediately.
    const settleReveal = (el) => {
      if (!el || !el.classList.contains('reveal')) return;
      el.style.transition = 'none';
      el.classList.add('in');
      void el.offsetWidth;
    };
    const section = document.getElementById((hash || '').replace(/^#/, ''));
    if (section) settleReveal(section.querySelector('.section-head'));
    settleReveal(heading.classList && heading.classList.contains('section-head') ? heading : null);
    settleReveal(heading.closest && heading.closest('.section-head'));

    const nav = document.querySelector('header.nav');
    const navH = nav ? nav.getBoundingClientRect().height : 0;
    const top = Math.max(
      0,
      heading.getBoundingClientRect().top + window.scrollY - navH - ANCHOR_GAP_PX
    );
    const b = behavior || (prefersReducedMotion() ? 'auto' : 'smooth');
    window.scrollTo({ top, behavior: b });
    return true;
  };

  document.addEventListener('click', (e) => {
    const anchor = e.target.closest && e.target.closest('a[href*="#"]');
    if (!anchor) return;
    const hash = samePageHash(anchor);
    if (!hash) return;
    if (hash === '#top') {
      e.preventDefault();
      window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
      if (history.pushState) history.pushState(null, '', '#top');
      else window.location.hash = 'top';
      return;
    }
    if (!headingForHash(hash)) return;
    e.preventDefault();
    if (history.pushState) history.pushState(null, '', hash);
    else window.location.hash = hash.slice(1);
    scrollToHash(hash);
  });

  window.addEventListener('hashchange', () => {
    if (location.hash && headingForHash(location.hash)) {
      scrollToHash(location.hash);
    }
  });

  if (location.hash && headingForHash(location.hash)) {
    // Override the browser's un-offset jump after layout settles
    const apply = () => scrollToHash(location.hash, 'auto');
    requestAnimationFrame(() => requestAnimationFrame(apply));
    window.addEventListener('load', apply, { once: true });
  }

  /* ---------- A2 docs menu (aa-global) ---------- */
  document.querySelectorAll('.aa-docs').forEach((wrap) => {
    const btn = wrap.querySelector('.aa-docs-btn');
    if (!btn) return;
    const setOpen = (open) => { wrap.classList.toggle('open', open); btn.setAttribute('aria-expanded', open ? 'true' : 'false'); };
    btn.addEventListener('click', (e) => { e.preventDefault(); setOpen(!wrap.classList.contains('open')); });
    wrap.addEventListener('keydown', (e) => { if (e.key === 'Escape') { setOpen(false); btn.focus(); } });
    document.addEventListener('click', (e) => { if (!wrap.contains(e.target)) setOpen(false); });
  });

  /* ---------- Sticky CTA visibility ---------- */
  const sticky = document.getElementById('stickyCTA');
  const hero = document.querySelector('.hero');
  if (sticky && hero) {
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) sticky.classList.add('visible');
          else sticky.classList.remove('visible');
        });
      },
      { threshold: 0, rootMargin: '-200px 0px 0px 0px' }
    );
    io.observe(hero);
  }

  /* ---------- Scroll reveals ---------- */
  const revealTargets = document.querySelectorAll(
    '.section-head, .pain-card, .ba-col, .kit-card, .step, .quote, .two-col-card, .pricing-card, .bonus-stack, .math-grid, .final-cta, .trust-strip, .hero-details-inner, .example-card, .related-card'
  );
  revealTargets.forEach((el) => el.classList.add('reveal'));

  const revealIO = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('in');
          revealIO.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.12 }
  );
  revealTargets.forEach((el) => revealIO.observe(el));

  /* ---------- Exit intent modal ---------- */
  const modal = document.getElementById('exitModal');
  if (modal) {
    const SHOWN_KEY = 'aa_exit_shown_v1';
    const open = () => {
      if (sessionStorage.getItem(SHOWN_KEY)) return;
      sessionStorage.setItem(SHOWN_KEY, '1');
      modal.classList.add('open');
      modal.setAttribute('aria-hidden', 'false');
      document.body.style.overflow = 'hidden';
    };
    const close = () => {
      modal.classList.remove('open');
      modal.setAttribute('aria-hidden', 'true');
      document.body.style.overflow = '';
    };

    modal.querySelectorAll('[data-close]').forEach((el) => el.addEventListener('click', close));
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && modal.classList.contains('open')) close();
    });

    const isTouch = window.matchMedia('(hover: none)').matches || 'ontouchstart' in window;

    if (!isTouch) {
      let armed = false;
      setTimeout(() => { armed = true; }, 8000); // arm after 8s so it isn't annoying
      document.addEventListener('mouseout', (e) => {
        if (!armed) return;
        if (!e.relatedTarget && e.clientY <= 4) open();
      });
    } else {
      // Mobile fallback: trigger near the FAQ scroll position once
      let triggered = false;
      const onScroll = () => {
        if (triggered) return;
        const scrolled = window.scrollY + window.innerHeight;
        const total = document.documentElement.scrollHeight;
        if (scrolled / total > 0.75) {
          triggered = true;
          open();
          window.removeEventListener('scroll', onScroll);
        }
      };
      window.addEventListener('scroll', onScroll, { passive: true });
    }
  }

  /* ---------- Free kit signup UX (MailerLite embed) ---------- */
  const mountFreeKitSignup = () => {
    const section = document.getElementById('free-kit-signup');
    if (!section) return;

    const box = section.querySelector('.ml-capture-box');
    const successPanel = section.querySelector('#ml-capture-success');
    const successBody = section.querySelector('#ml-capture-success-body');
    if (!box || !successPanel || !successBody) return;

    const SESSION_KEY = 'aa_free_kit_signup_v4';
    let submitAttempted = false;
    let pollTimer = null;
    let resetTimer = null;

    const isVisible = (el) => {
      if (!el) return false;
      const style = window.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden') return false;
      return el.getClientRects().length > 0;
    };

    const getEmail = () => {
      const input = box.querySelector('input[type="email"]');
      return input?.value?.trim() || '';
    };

    const captureMailerLiteMessage = () => {
      const selectors = [
        '.ml-form-successBody .ml-form-successContent',
        '.row-success .ml-form-successContent',
        '.ml-form-successBody',
        '.row-success',
      ];
      for (const sel of selectors) {
        const el = box.querySelector(sel);
        if (isVisible(el)) {
          return el.innerHTML.trim();
        }
      }
      return '';
    };

    const mailerLiteSucceeded = () => {
      if (!submitAttempted) return false;
      const successEl = box.querySelector('.ml-form-successBody, .row-success');
      return isVisible(successEl);
    };

    const mailerLiteFailed = () => {
      if (!submitAttempted) return false;
      return !!box.querySelector('.ml-form-fieldRow .ml-error, .ml-form-fieldRow .invalid-feedback, .ml-form-embedContainer .error');
    };

    const kitReadyMessage = (email) =>
      `<p><strong>You're in — grab the kit now.</strong></p>` +
      `<p>Three Cursor rules, LEARNING_LOG template, 3-minute install. No need to wait for email.</p>` +
      `<p style="margin:16px 0 0"><a class="btn btn-accent btn-lg" href="thank-you-free.html?utm_source=site&utm_medium=signup_success&utm_campaign=free_kit">Download free starter kit</a></p>` +
      (email
        ? `<p style="font-size:0.85rem;color:var(--text-muted);margin:12px 0 0">We also emailed <strong>${email}</strong> a backup link.</p>`
        : '');

    const fallbackMessage = (email) => kitReadyMessage(email);

    const clearPoll = () => {
      if (pollTimer) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
      if (resetTimer) {
        window.clearTimeout(resetTimer);
        resetTimer = null;
      }
    };

    const showSuccess = (email, messageHtml, fromSession = false) => {
      clearPoll();

      box.classList.remove('is-submitting');
      box.classList.add('is-submitted');

      const nativeHtml = captureMailerLiteMessage();
      const html = messageHtml || kitReadyMessage(email) || nativeHtml;

      /* Prefer our download CTA over MailerLite's generic "check your inbox" copy */
      const useNative = false;

      box.classList.toggle('ml-native-success', useNative);
      box.classList.toggle('use-custom-success', !useNative);

      const btn = box.querySelector('button[type="submit"], button.primary');
      if (btn) {
        btn.classList.remove('is-loading');
        btn.removeAttribute('aria-busy');
      }

      if (useNative) {
        successPanel.hidden = true;
      } else {
        successBody.innerHTML = html;
        successPanel.hidden = false;
      }

      try {
        sessionStorage.setItem(
          SESSION_KEY,
          JSON.stringify({
            email: email || '',
            messageHtml: html,
            useNative,
            at: Date.now(),
          })
        );
      } catch (_) { /* private mode */ }
    };

    const setSubmitting = (on) => {
      box.classList.toggle('is-submitting', on);
      const btn = box.querySelector('button[type="submit"], button.primary');
      if (!btn) return;
      if (on) {
        if (!btn.dataset.aaOriginalLabel) {
          btn.dataset.aaOriginalLabel = btn.textContent.trim();
        }
        btn.textContent = 'Sending…';
        btn.classList.add('is-loading');
        btn.setAttribute('aria-busy', 'true');
      } else if (!box.classList.contains('is-submitted')) {
        btn.textContent = btn.dataset.aaOriginalLabel || 'Submit';
        btn.classList.remove('is-loading');
        btn.removeAttribute('aria-busy');
      }
    };

    const watchForOutcome = () => {
      clearPoll();
      pollTimer = window.setInterval(() => {
        if (mailerLiteSucceeded()) {
          showSuccess(getEmail());
          return;
        }
        if (mailerLiteFailed()) {
          submitAttempted = false;
          setSubmitting(false);
          clearPoll();
        }
      }, 200);

      resetTimer = window.setTimeout(() => {
        if (!box.classList.contains('is-submitted')) {
          submitAttempted = false;
          setSubmitting(false);
        }
        clearPoll();
      }, 30000);
    };

    const markSubmitStarted = () => {
      if (box.classList.contains('is-submitted') || box.classList.contains('is-submitting')) {
        return false;
      }
      submitAttempted = true;
      setSubmitting(true);
      watchForOutcome();
      return true;
    };

    try {
      const saved = sessionStorage.getItem(SESSION_KEY);
      if (saved) {
        const { email, messageHtml, useNative } = JSON.parse(saved);
        submitAttempted = true;
        showSuccess(email, messageHtml, true);
        box.classList.toggle('ml-native-success', !!useNative);
        box.classList.toggle('use-custom-success', !useNative);
        return;
      }
    } catch (_) { /* ignore */ }

    /* Bubble phase only — never block MailerLite's own click/submit handlers */
    box.addEventListener('submit', (e) => {
      if (box.classList.contains('is-submitted')) {
        e.preventDefault();
        return;
      }
      markSubmitStarted();
    });

    const observer = new MutationObserver(() => {
      if (box.classList.contains('is-submitted')) return;
      if (mailerLiteSucceeded()) {
        showSuccess(getEmail());
      }
    });
    observer.observe(box, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['style', 'class'],
    });
  };

  mountFreeKitSignup();
})();
