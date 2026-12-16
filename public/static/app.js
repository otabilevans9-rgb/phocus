/* PHOCUS client: theme, menus, toasts, command palette, charts, htmx glue. Kept small on purpose. */
(function () {
  const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  // navigate like a normal boosted link (keeps URL history, no full reload)
  function nav(url) {
    if (!window.htmx) { location.href = url; return; }
    const a = document.createElement('a'); a.href = url; a.style.display = 'none';
    document.body.appendChild(a); htmx.process(a); a.click(); setTimeout(() => a.remove(), 0);
  }
  window.nav = nav;

  // ---------- theme ----------
  window.toggleTheme = function () {
    const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem('theme', t); } catch (e) {}
    $$('canvas[data-chart]').forEach(c => { if (c._chart) { c._chart.destroy(); c._chart = null; } });
    initCharts(document);
  };

  // ---------- dropdown menus ----------
  document.addEventListener('click', e => {
    const t = e.target.closest('[data-menu]');
    $$('.menu.open').forEach(m => { if (!t || m !== t.closest('.menu')) m.classList.remove('open'); });
    if (t) { t.closest('.menu').classList.toggle('open'); e.preventDefault(); }
    const row = e.target.closest('tr[data-href]');
    if (row && !e.target.closest('a,button,input,form')) {
      nav(row.dataset.href);
    }
  });

  // ---------- toasts ----------
  function initToasts(root) {
    $$('.toast', root).forEach(t => {
      if (t._t) return; t._t = 1;
      setTimeout(() => { t.style.transition = 'opacity .4s'; t.style.opacity = 0; setTimeout(() => t.remove(), 400); }, t.classList.contains('danger') ? 9000 : 5000);
    });
  }

  // ---------- command palette ----------
  let items = [], sel = 0, timer;
  function openCmd() {
    const m = $('#cmdk'); if (!m) return;
    m.classList.add('open'); const i = $('#cmdk-in'); i.value = ''; i.focus(); search('');
  }
  function closeCmd() { const m = $('#cmdk'); m && m.classList.remove('open'); }
  window.openCmd = openCmd; window.closeCmd = closeCmd;
  function render(data) {
    const list = $('#cmdk-list'); items = []; let html = '';
    for (const sec of data) {
      if (!sec.items.length) continue;
      html += `<div class="cmdk-sec">${sec.title}</div>`;
      for (const it of sec.items) {
        items.push(it);
        html += `<div class="cmdk-item" data-i="${items.length - 1}"><span>${esc(it.label)}</span><span class="s">${esc(it.sub || '')}</span></div>`;
      }
    }
    list.innerHTML = html || '<div class="empty small">No matches</div>'; sel = 0; mark();
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
  function mark() { $$('.cmdk-item').forEach((el, i) => el.classList.toggle('on', i === sel)); const on = $('.cmdk-item.on'); on && on.scrollIntoView({ block: 'nearest' }); }
  function go(it) { closeCmd(); if (it) nav(it.href); }
  function search(q) {
    clearTimeout(timer);
    timer = setTimeout(() => fetch('/search?q=' + encodeURIComponent(q)).then(r => r.json()).then(render).catch(() => {}), q ? 120 : 0);
  }
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openCmd(); return; }
    const m = $('#cmdk'); if (!m || !m.classList.contains('open')) return;
    if (e.key === 'Escape') closeCmd();
    else if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, items.length - 1); mark(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); mark(); e.preventDefault(); }
    else if (e.key === 'Enter') { go(items[sel]); e.preventDefault(); }
  });
  document.addEventListener('input', e => { if (e.target.id === 'cmdk-in') search(e.target.value); });
  document.addEventListener('click', e => {
    const it = e.target.closest('.cmdk-item'); if (it) go(items[+it.dataset.i]);
    if (e.target.id === 'cmdk') closeCmd();
  });

  // ---------- charts (Chart.js, data embedded in the page; no extra requests) ----------
  function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }
  const PAL = ['#0d9488', '#6366f1', '#f59e0b', '#ef4444', '#06b6d4', '#a855f7', '#22c55e', '#ec4899', '#64748b', '#84cc16'];
  function initCharts(root) {
    if (!window.Chart) return;
    const ink = css('--muted'), grid = css('--line');
    Chart.defaults.font.family = 'Inter, system-ui, sans-serif'; Chart.defaults.font.size = 11.5; Chart.defaults.color = ink;
    $$('canvas[data-chart]', root).forEach(c => {
      if (c._chart) return;
      const spec = JSON.parse(c.dataset.chart), type = spec.type || 'bar', spark = spec.spark;
      const ds = spec.datasets.map((d, i) => {
        const col = d.color || PAL[i % PAL.length];
        const base = { label: d.label, data: d.data, borderWidth: type === 'line' ? 2 : 0, tension: .35, pointRadius: spark ? 0 : 2.5, pointHoverRadius: 5 };
        if (type === 'doughnut' || type === 'pie' || type === 'polarArea') return Object.assign(base, { backgroundColor: d.colors || PAL, borderWidth: 2, borderColor: css('--surface'), hoverOffset: 6 });
        if (type === 'line') {
          const ctx = c.getContext('2d'), g = ctx.createLinearGradient(0, 0, 0, c.height || 200);
          g.addColorStop(0, col + '55'); g.addColorStop(1, col + '00');
          return Object.assign(base, { borderColor: col, backgroundColor: g, fill: d.fill !== false, pointBackgroundColor: col });
        }
        return Object.assign(base, { backgroundColor: d.colors || col, borderRadius: 6, maxBarThickness: 38, stack: d.stack });
      });
      const round = type === 'doughnut' || type === 'pie' || type === 'polarArea';
      const opts = {
        responsive: true, maintainAspectRatio: false, animation: { duration: 500 }, indexAxis: spec.horizontal ? 'y' : 'x',
        interaction: { mode: round ? 'nearest' : 'index', intersect: false },
        plugins: {
          legend: { display: !spark && (round || ds.length > 1), position: round ? 'right' : 'top', align: 'end', labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, padding: 12 } },
          tooltip: { enabled: true, backgroundColor: '#0f172a', titleColor: '#fff', bodyColor: '#e2e8f0', padding: 10, cornerRadius: 8, displayColors: true, boxPadding: 4,
            callbacks: spec.money ? { label: x => ` ${x.dataset.label || x.label}: GHS ${Number(x.raw).toLocaleString(undefined, { minimumFractionDigits: 2 })}` } : {} }
        },
        cutout: type === 'doughnut' ? '68%' : undefined,
        onClick: (evt, els) => { if (spec.links && els.length) { const u = spec.links[els[0].index]; if (u) location.href = u; } },
        onHover: (evt, els) => { evt.native.target.style.cursor = spec.links && els.length ? 'pointer' : 'default'; }
      };
      if (!round) opts.scales = spark ? { x: { display: false }, y: { display: false, beginAtZero: true } } : {
        x: { grid: { display: false }, stacked: !!spec.stacked, ticks: { maxRotation: 0, autoSkipPadding: 12 } },
        y: { grid: { color: grid }, border: { display: false }, beginAtZero: true, stacked: !!spec.stacked, ticks: { precision: 0 } }
      };
      if (spec.horizontal && opts.scales) {
        opts.scales.x.grid = { color: grid }; opts.scales.y.grid = { display: false };
        opts.scales.y.ticks = { callback: function (v) { const l = this.getLabelForValue(v); return l.length > 24 ? l.slice(0, 23) + '…' : l; } };
      }
      c._chart = new Chart(c, { type, data: { labels: spec.labels, datasets: ds }, options: opts });
    });
  }

  // ---------- notifications poll (cheap single count query) ----------
  function pollBell() {
    const b = $('#bell-count'); if (!b || document.hidden) return;
    fetch('/notifications/count').then(r => r.json()).then(d => {
      b.textContent = d.n; b.style.display = d.n ? 'grid' : 'none';
    }).catch(() => {});
  }
  setInterval(pollBell, 60000);

  function boot(root) { initToasts(root); initCharts(root); }
  document.addEventListener('DOMContentLoaded', () => boot(document));
  document.addEventListener('htmx:afterSettle', e => boot(document));
  // downloads, files, print pages and new-tab links must not be swapped into the page
  document.addEventListener('htmx:beforeRequest', e => {
    const cfg = e.detail.requestConfig || {}, el = e.detail.elt, path = cfg.path || '';
    if (cfg.verb === 'get' && el && el.tagName === 'A') {
      if (el.target === '_blank') { e.preventDefault(); window.open(path, '_blank'); return; }
      if (/export=|\/files\/|\/print|\.csv|\/letter|\/logout/.test(path) || el.hasAttribute('download')) { e.preventDefault(); location.href = path; return; }
    }
  });
  document.addEventListener('htmx:beforeRequest', () => { const p = $('#progress'); p && (p.style.opacity = 1, p.classList.add('go')); });
  document.addEventListener('htmx:afterRequest', () => { const p = $('#progress'); if (p) { p.style.width = '100%'; setTimeout(() => { p.classList.remove('go'); p.style.width = 0; p.style.opacity = 0; }, 250); } });
})();
