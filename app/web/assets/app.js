/* NovaPay shared helpers: config, API wrapper (live or read-only demo), money, time, page shell.
   NovaPay is a fictional company created for The Cloud Bootcamp's AI Agents Bootcamp. */
(function () {
  'use strict';
  var CFG = Object.assign({ apiBase: '/api', demo: false, appUrl: '', track: 'all' }, window.NOVAPAY_CONFIG || {});
  CFG.apiBase = String(CFG.apiBase || '/api').replace(/\/+$/, '');
  var TZ = 'America/Chicago';
  var NP = (window.NP = { cfg: CFG, tz: TZ });

  /* ---------- money: ALWAYS from integer cents, one helper ---------- */
  NP.formatMoney = function (cents) {
    var n = Math.trunc(Number(cents) || 0);
    var neg = n < 0, a = Math.abs(n);
    var dollars = Math.floor(a / 100), c = a % 100;
    return (neg ? '-' : '') + '$' + dollars.toLocaleString('en-US') + '.' + (c < 10 ? '0' : '') + c;
  };
  // "4.85" -> 485, exactly (string arithmetic, never floats)
  NP.priceToCents = function (price) {
    var s = String(price == null ? '0' : price).trim();
    var neg = s.charAt(0) === '-'; if (neg) s = s.slice(1);
    var parts = s.split('.');
    var c = parseInt(parts[0] || '0', 10) * 100 + parseInt(((parts[1] || '') + '00').slice(0, 2), 10);
    return neg ? -c : c;
  };

  /* ---------- small utils ---------- */
  NP.esc = function (v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  };
  NP.$ = function (sel, root) { return (root || document).querySelector(sel); };
  function parts(iso, opts) {
    var d = new Date(iso);
    if (isNaN(d)) return null;
    return new Intl.DateTimeFormat('en-US', Object.assign({ timeZone: TZ }, opts)).format(d);
  }
  NP.fmtTime = function (iso) { return parts(iso, { hour: 'numeric', minute: '2-digit' }) || '-'; };
  NP.fmtTimeSec = function (iso) { return parts(iso, { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) || '-'; };
  NP.fmtDay = function (iso) { return parts(iso, { weekday: 'short', month: 'short', day: 'numeric' }) || '-'; };
  NP.fmtLongDay = function (iso) { return parts(iso, { weekday: 'long', month: 'long', day: 'numeric' }) || '-'; };
  NP.fmtDateTime = function (iso) { return parts(iso, { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' }) || '-'; };
  // YYYY-MM-DD in Bean & Bloom's time zone
  NP.ctDate = function (iso) {
    var d = new Date(iso); if (isNaN(d)) return '';
    return new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
  };
  NP.ago = function (iso) {
    var s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
    if (isNaN(s)) return '';
    if (s < 45) return 'just now';
    if (s < 3600) return Math.round(s / 60) + ' min ago';
    if (s < 86400) return Math.round(s / 3600) + ' h ago';
    return Math.round(s / 86400) + ' d ago';
  };
  NP.itemsText = function (items) {
    return (items || []).map(function (i) { return (i.qty > 1 ? i.qty + ' x ' : '') + i.name; }).join(', ');
  };

  /* ---------- errors ---------- */
  function ApiError(status, code, message, path) {
    this.status = status; this.code = code || 'error'; this.message = message || 'Something went wrong.'; this.path = path;
  }
  ApiError.prototype = Object.create(Error.prototype);
  NP.ApiError = ApiError;

  /* ---------- API: live ---------- */
  function liveApi(method, path, body) {
    var opts = { method: method, headers: { Accept: 'application/json' }, cache: 'no-store' };
    if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
    return fetch(CFG.apiBase + path, opts).then(function (res) {
      return res.text().then(function (txt) {
        var data = null;
        try { data = txt ? JSON.parse(txt) : null; } catch (e) { data = null; }
        if (!res.ok) {
          throw new ApiError(res.status, data && data.error, (data && data.message) || ('The API answered ' + res.status + ' ' + (res.statusText || '')).trim() + '.', path);
        }
        if (data === null) throw new ApiError(res.status, 'bad_json', 'The API answered, but not with JSON.', path);
        return data;
      });
    }, function () {
      throw new ApiError(0, 'network', 'The NovaPay API did not answer.', path);
    });
  }

  /* ---------- API: read-only demo (demo-data.json + sessionStorage) ---------- */
  var DEMO_KEY = 'novapay-demo-writes-v1';
  var demoBase = null;
  function shiftIso(iso, ms) { return new Date(new Date(iso).getTime() + ms).toISOString().replace(/\.\d{3}Z$/, 'Z'); }
  function loadDemo() {
    if (demoBase) return Promise.resolve(demoBase);
    return fetch('/demo-data.json', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new ApiError(r.status, 'demo_data', 'The demo data file is missing.', '/demo-data.json');
      return r.json();
    }).then(function (d) {
      var now = Date.now();
      // Move everything by whole days so shop hours stay real: the data's last day becomes today,
      // or yesterday when Bean & Bloom's morning (09:45 Austin time) has not happened yet.
      var hm = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(now)).split(':');
      var early = (parseInt(hm[0], 10) % 24) * 60 + parseInt(hm[1], 10) < 9 * 60 + 45;
      var anchor = new Date(d.anchor_date + 'T12:00:00Z').getTime();
      var todayCT = new Date(NP.ctDate(new Date(now).toISOString()) + 'T12:00:00Z').getTime();
      var dayMs = (Math.round((todayCT - anchor) / 86400000) - (early ? 1 : 0)) * 86400000;
      function move(list) {
        return list.map(function (x) { x.created_at = shiftIso(x.created_at, dayMs); return x; })
          .filter(function (x) { return new Date(x.created_at).getTime() <= now; });
      }
      d.payments = move(d.payments); d.refunds = move(d.refunds); d.payouts = move(d.payouts);
      d.status.updated_at = new Date(now - 2 * 60000).toISOString().replace(/\.\d{3}Z$/, 'Z');
      demoBase = d;
      return d;
    });
  }
  function readWrites() {
    try { return JSON.parse(sessionStorage.getItem(DEMO_KEY)) || { payments: [], refunds: [] }; }
    catch (e) { return { payments: [], refunds: [] }; }
  }
  function saveWrites(w) { try { sessionStorage.setItem(DEMO_KEY, JSON.stringify(w)); } catch (e) { /* private mode */ } }
  function demoState(d) {
    var w = readWrites();
    var payments = w.payments.concat(d.payments).map(function (p) { return Object.assign({}, p); });
    var refunds = w.refunds.concat(d.refunds);
    var byId = {};
    payments.forEach(function (p) { byId[p.id] = p; });
    w.refunds.forEach(function (r) { var p = byId[r.payment_id]; if (p) { p.status = 'refunded'; p.refunded_cents = r.amount_cents; } });
    payments.sort(function (a, b) { return a.created_at < b.created_at ? 1 : -1; });
    refunds.sort(function (a, b) { return a.created_at < b.created_at ? 1 : -1; });
    return { payments: payments, refunds: refunds, byId: byId };
  }
  function demoSummary(st) {
    var today = st.payments.length ? NP.ctDate(st.payments[0].created_at) : NP.ctDate(new Date().toISOString());
    var t = { sales_cents: 0, fees_cents: 0, refunds_cents: 0, net_cents: 0, count: 0 };
    st.payments.forEach(function (p) {
      if (NP.ctDate(p.created_at) === today) { t.sales_cents += p.amount_cents; t.fees_cents += p.fee_cents; t.count++; }
    });
    st.refunds.forEach(function (r) { if (NP.ctDate(r.created_at) === today) t.refunds_cents += r.amount_cents; });
    t.net_cents = t.sales_cents - t.fees_cents - t.refunds_cents;
    var days = [];
    for (var i = 6; i >= 0; i--) {
      var date = NP.ctDate(new Date(new Date(today + 'T12:00:00Z').getTime() - i * 86400000).toISOString());
      var s = 0, c = 0;
      st.payments.forEach(function (p) { if (NP.ctDate(p.created_at) === date) { s += p.amount_cents; c++; } });
      days.push({ date: date, sales_cents: s, count: c });
    }
    return { today: t, last_7_days: days, next_payout: { amount_cents: Math.max(t.net_cents, 0), scheduled_for: '18:00 America/Chicago' } };
  }
  function demoReceipt(p) {
    var exact = (p.items || []).reduce(function (s, i) { return s + NP.priceToCents(i.price) * (i.qty || 1); }, 0);
    return { id: p.receipt_id, payment_id: p.id, merchant: 'Bean & Bloom Coffee', created_at: p.created_at,
      items: p.items, amount_display: NP.formatMoney(exact), card_last4: p.card_last4, receipt_url: p.receipt_url || null };
  }
  function rid(prefix) {
    var a = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789', s = prefix;
    for (var i = 0; i < 14; i++) s += a[Math.floor(Math.random() * a.length)];
    return s;
  }
  function demoApi(method, path, body) {
    return loadDemo().then(function (d) {
      var st = demoState(d);
      var q = path.split('?'), p = q[0].replace(/\/+$/, ''), params = new URLSearchParams(q[1] || '');
      var m;
      if (method === 'GET') {
        if (p === '/health') return { ok: true, service: 'novapay-api', version: '1.0.0' };
        if (p === '/menu') return d.menu;
        if (p === '/payments') {
          var lim = parseInt(params.get('limit') || '50', 10);
          return { payments: st.payments.slice(0, lim), summary: demoSummary(st) };
        }
        if ((m = p.match(/^\/payments\/([^/]+)$/))) {
          if (st.byId[m[1]]) return { payment: st.byId[m[1]] };
          throw new ApiError(404, 'not_found', 'No payment with that id.', path);
        }
        if ((m = p.match(/^\/receipts\/([^/]+)$/))) {
          var id = decodeURIComponent(m[1]);
          var pay = st.payments.filter(function (x) { return x.receipt_id === id || x.id === id; })[0];
          if (pay) return { receipt: demoReceipt(pay) };
          throw new ApiError(404, 'not_found', 'No receipt with that id.', path);
        }
        if (p === '/refunds') return { refunds: st.refunds };
        if (p === '/payouts') return { payouts: d.payouts, next_payout: demoSummary(st).next_payout };
        if (p === '/status') return d.status;
      }
      if (method === 'POST' && p === '/payments') {
        var card = String(body && body.card_number || '').replace(/\D/g, '');
        var items = (body && body.items) || [];
        if (!items.length) throw new ApiError(400, 'empty_cart', 'Add at least one item.', path);
        if (card !== '4242424242424242') throw new ApiError(402, 'card_declined', 'Your card was declined. Use the test card 4242 4242 4242 4242.', path);
        var menu = d.menu.items, lines = [];
        // The planted 1-cent bug, same as the API: add float prices in menu order, then cut with trunc.
        var total = 0;
        menu.forEach(function (mi) {
          var want = items.filter(function (x) { return x.id === mi.id; })[0];
          if (!want || !(want.qty > 0)) return;
          lines.push({ id: mi.id, name: mi.name, qty: want.qty, price: mi.price });
          for (var k = 0; k < want.qty; k++) total += parseFloat(mi.price);
        });
        if (!lines.length) throw new ApiError(400, 'unknown_item', 'Those items are not on the menu.', path);
        var amount = Math.trunc(total * 100);
        var fee = Math.floor((amount * 29 + 500) / 1000) + 30; // 2.9% in whole cents + 30 cents
        var pay2 = { id: rid('pay_'), merchant_id: 'bean-and-bloom', created_at: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
          items: lines, amount_cents: amount, fee_cents: fee, net_cents: amount - fee, currency: 'usd', status: 'succeeded',
          refunded_cents: 0, card_last4: card.slice(-4), source: 'customer', receipt_id: rid('rcpt_'), receipt_url: null };
        var w = readWrites(); w.payments.unshift(pay2); saveWrites(w);
        return { payment: pay2, receipt: demoReceipt(pay2) };
      }
      if (method === 'POST' && p === '/refunds') {
        var target = st.byId[body && body.payment_id];
        if (!target) throw new ApiError(404, 'not_found', 'No payment with that id.', path);
        if (target.status === 'refunded') throw new ApiError(409, 'already_refunded', 'This payment was already refunded.', path);
        var ref = { id: rid('ref_'), payment_id: target.id, amount_cents: target.amount_cents,
          created_at: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), reason: 'requested_by_customer' };
        var w2 = readWrites(); w2.refunds.unshift(ref); saveWrites(w2);
        return { refund: ref };
      }
      if (method === 'POST' && p === '/payouts/run') throw new ApiError(403, 'forbidden', 'Only the legacy server can run payouts.', path);
      throw new ApiError(404, 'not_found', 'That endpoint does not exist.', path);
    });
  }

  NP.api = function (path, opts) {
    opts = opts || {};
    var method = (opts.method || 'GET').toUpperCase();
    return CFG.demo ? demoApi(method, path, opts.body) : liveApi(method, path, opts.body);
  };
  NP.get = function (path) { return NP.api(path); };
  NP.post = function (path, body) { return NP.api(path, { method: 'POST', body: body }); };

  /* ---------- UI helpers ---------- */
  NP.errorHtml = function (err, what) {
    var e = err || {};
    var where = CFG.demo ? '/demo-data.json' : CFG.apiBase + (e.path || '');
    var detail = e.status ? 'It answered <code>' + NP.esc(e.status) + '</code>: ' + NP.esc(e.message) : NP.esc(e.message || 'No answer.');
    return '<div class="state error" role="alert"><div class="icon" aria-hidden="true">!</div>' +
      '<h3>We could not load ' + NP.esc(what || 'this page') + '</h3>' +
      '<p>The page is up, but the NovaPay API at <code>' + NP.esc(where) + '</code> did not give us the data. ' + detail + '</p>' +
      '<button class="btn" type="button" data-retry>Try again</button></div>';
  };
  NP.showError = function (el, err, what, retry) {
    el.innerHTML = NP.errorHtml(err, what);
    var b = el.querySelector('[data-retry]');
    if (b && retry) b.addEventListener('click', retry);
  };
  NP.emptyHtml = function (title, text, icon) {
    return '<div class="state"><div class="icon" aria-hidden="true">' + (icon || '·') + '</div><h3>' + NP.esc(title) + '</h3><p>' + NP.esc(text) + '</p></div>';
  };
  NP.loadingRows = function (n) {
    var s = '<div class="card-pad" aria-busy="true" aria-label="Loading">';
    for (var i = 0; i < (n || 4); i++) s += '<div class="skel" style="margin:14px 0;width:' + (92 - i * 9) + '%"></div>';
    return s + '</div>';
  };
  var toastTimer;
  NP.toast = function (msg, isErr) {
    var t = NP.$('#np-toast');
    if (!t) { t = document.createElement('div'); t.id = 'np-toast'; t.className = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
    t.textContent = msg; t.classList.toggle('err', !!isErr);
    requestAnimationFrame(function () { t.classList.add('show'); });
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.classList.remove('show'); }, 3600);
  };
  NP.badge = function (source) {
    var s = ['customer', 'robot', 'seed'].indexOf(source) >= 0 ? source : 'seed';
    return '<span class="badge ' + s + '">' + NP.esc(source || 'unknown') + '</span>';
  };
  NP.every = function (ms, fn) {
    var id = setInterval(function () { if (!document.hidden) fn(); }, ms);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) fn(); });
    return id;
  };

  /* ---------- page shell: nav, footer, demo ribbon ---------- */
  var LINKS = [['checkout', '/checkout', 'Checkout'], ['dashboard', '/dashboard', 'Dashboard'], ['refunds', '/refunds', 'Refunds'],
    ['payouts', '/payouts', 'Payouts'], ['status', '/status', 'Status']];
  NP.shell = function (active) {
    var top = document.createElement('header');
    top.className = 'topbar';
    top.innerHTML = '<div class="wrap"><a class="brand" href="/" aria-label="NovaPay home"><img src="/assets/logo.svg" alt="" width="28" height="28">NovaPay</a>' +
      '<nav class="nav" aria-label="Main">' + LINKS.map(function (l) {
        return '<a href="' + l[1] + '"' + (l[0] === active ? ' aria-current="page"' : '') + '>' + l[2] + '</a>';
      }).join('') + '</nav>' +
      '<span class="env" id="np-env"><span class="dot" id="np-env-dot"></span><span id="np-env-txt">' + (CFG.demo ? 'Demo data' : 'Checking API') + '</span></span></div>';
    document.body.insertBefore(top, document.body.firstChild);
    if (CFG.demo) {
      var rb = document.createElement('div');
      rb.className = 'ribbon';
      rb.innerHTML = '<strong>Read-only demo.</strong> Nothing you do here is saved or charged; it lives only in this browser tab.';
      document.body.insertBefore(rb, document.body.firstChild);
    }
    var f = document.createElement('footer');
    f.className = 'footer';
    f.innerHTML = '<div class="wrap"><span>NovaPay is a fictional company created for The Cloud Bootcamp\'s AI Agents Bootcamp.</span>' +
      '<span>Times shown in Austin time (CT). Test card only: no real money moves.</span></div>';
    document.body.appendChild(f);
    // tiny health check for the header dot
    var dot = NP.$('#np-env-dot'), txt = NP.$('#np-env-txt');
    NP.get('/health').then(function (h) {
      dot.className = 'dot ok'; txt.textContent = CFG.demo ? 'Demo data' : 'API online' + (h && h.version ? ' · v' + h.version : '');
    }, function () { dot.className = 'dot bad'; txt.textContent = 'API not answering'; });
  };
})();
