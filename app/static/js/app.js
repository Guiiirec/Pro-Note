/* ProNote+ : scripts communs */
const PN = (() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

  // Icônes (mêmes tracés que les modèles Jinja, jeu lucide, trait 1,5)
  function icon(name, cls = '') {
    const d = (window.PN_ICONS || {})[name] || '';
    return `<svg class="ico ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      method: opts.method || 'GET',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      credentials: 'same-origin',
    });
    let data = null;
    try { data = await res.json(); } catch (e) { /* vide */ }
    if (!res.ok) throw new Error((data && data.error) || `Erreur ${res.status}`);
    return data;
  }

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (v, d = 2) => (v === null || v === undefined) ? '–' : (+v).toFixed(d).replace(/\.?0+$/, '').replace('.', ',');
  const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  const JOURS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
  const date = (iso, wd = true) => { const d = new Date(iso.length <= 10 ? iso + 'T12:00' : iso); return `${wd ? JOURS[d.getDay()] + ' ' : ''}${d.getDate()} ${MOIS[d.getMonth()]}`; };
  const level = (avg, target) => avg == null ? 'none' : avg >= target ? 'great' : avg >= target - 1.5 ? 'close' : avg >= 10 ? 'warn' : 'bad';
  const subject = (s) => (s || '').toLowerCase().split(' ').map((w, i) => (i && ['de', 'du', 'des', 'et', 'la', 'le', 'les', '&'].includes(w)) ? w
    : ['lv1', 'lv2', 'lv3', 'ses', 'svt', 'eps', 'snt', 'nsi', 'emc', 'hlp', 'hggsp'].includes(w) ? w.toUpperCase()
      : w.split('-').map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join('-')).join(' ');

  // ---------------- Toast & modal ----------------
  let toastTimer;
  function toast(msg, ms = 2800) {
    const t = document.getElementById('toast');
    t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, ms);
  }
  const modal = document.getElementById('modal');
  let lastFocus = null;
  function openModal(html) {
    if (modal.hidden) lastFocus = document.activeElement;
    document.getElementById('modal-body').innerHTML = html;
    modal.hidden = false; document.body.style.overflow = 'hidden';
    modal.querySelector('.modal-close').focus({ preventScroll: true });
  }
  function closeModal() {
    modal.hidden = true; document.body.style.overflow = '';
    window.dispatchEvent(new Event('modalclose'));
    lastFocus?.focus?.({ preventScroll: true });
  }
  modal.addEventListener('click', (e) => { if (e.target.closest('[data-close]')) closeModal(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !modal.hidden) closeModal(); });

  // ---------------- Synchronisation ----------------
  const sync = document.querySelector('.sync');
  function ago(iso) {
    if (!iso) return 'jamais synchronisé';
    const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (m < 1) return "à l'instant";
    if (m < 60) return `il y a ${m} min`;
    const h = Math.round(m / 60);
    return h < 24 ? `il y a ${h} h` : `le ${date(iso, false)}`;
  }
  function renderSync() {
    if (!sync) return;
    sync.querySelector('.sync-label').textContent = 'Mis à jour ' + ago(sync.dataset.fetched);
  }
  renderSync(); setInterval(renderSync, 30000);

  async function pollUntilFresh() {
    const before = sync.dataset.fetched;
    const btn = document.getElementById('refresh-btn');
    btn?.classList.add('spin');
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 2500));
      try {
        const st = await api('/api/status');
        if (!st.refreshing) {
          btn?.classList.remove('spin');
          if (st.fetched_at && st.fetched_at !== before) location.reload();
          return;
        }
      } catch (e) { break; }
    }
    btn?.classList.remove('spin');
  }
  if (sync && sync.dataset.refreshing === '1') pollUntilFresh();

  document.getElementById('refresh-btn')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    btn.classList.add('spin'); btn.disabled = true;
    try { await api('/api/refresh', { method: 'POST' }); toast('Données mises à jour'); setTimeout(() => location.reload(), 400); }
    catch (err) { toast(err.message, 4000); btn.classList.remove('spin'); btn.disabled = false; }
  });

  // ---------------- Devoirs : cocher ----------------
  document.addEventListener('click', async (e) => {
    const chk = e.target.closest('.hw-check');
    if (!chk) return;
    e.stopPropagation();
    const on = !chk.classList.contains('on');
    chk.classList.toggle('on', on); chk.setAttribute('aria-pressed', on);
    document.querySelectorAll(`[data-hw="${CSS.escape(chk.dataset.id)}"]`).forEach((el) => {
      el.classList.toggle('done', on); el.querySelector('.hw-check')?.classList.toggle('on', on); el.dataset.done = on ? '1' : '0';
    });
    try { await api(`/api/homework/${encodeURIComponent(chk.dataset.id)}/done`, { method: 'POST', body: { done: on } }); }
    catch (err) { toast(err.message); chk.classList.toggle('on', !on); }
  });

  // ---------------- Détail d'une matière (notes) ----------------
  let detailChart;
  async function showSubject(name, period, gradeId) {
    openModal('<div class="empty"><span class="loader"></span></div>');
    let r;
    try { r = await api(`/api/notes/subject?matiere=${encodeURIComponent(name)}&periode=${encodeURIComponent(period || '')}`); }
    catch (err) { openModal(`<div class="alert alert-error">${icon('alert')}<span>${esc(err.message)}</span></div>`); return; }
    const row = r.row, lv = r.level;
    const grades = r.grades.map((g) => {
      const glv = level(g.value20, r.target);
      return `<div class="detail-grade lv-${glv}${g.id === gradeId ? ' focus' : ''}">
        <div><b class="lv-text">${esc(g.raw)}</b><span class="muted">/${num(g.out_of)}</span> <span class="meta">coef ${num(g.coef)}</span><br><span class="text-2">${esc(g.comment || 'Évaluation')}</span></div>
        <div style="text-align:right"><span class="meta">${date(g.date)}</span><br><span class="text-2">classe ${num(g.class_avg)} · ${num(g.min)} à ${num(g.max)}</span></div>
      </div>`;
    }).join('') || '<div class="empty">Aucune note.</div>';
    const needed = r.needed > 20 ? 'hors d’atteinte en un seul contrôle'
      : r.needed <= 0 ? 'déjà assuré' : `il faut ${num(r.needed)}/20 au prochain contrôle (coef 1)`;
    const next = (r.next || []).map((s) => `<div class="list-row small"><span>${date(s.start)}</span><span class="meta">${esc(s.hstart)}</span>${s.state_label ? `<span class="state state-${s.state}">${esc(s.state_label)}</span>` : ''}</div>`).join('');
    openModal(`
      <div class="detail-head"><span class="dot" style="background:${esc(row.color)};width:12px;height:12px"></span><h2>${esc(row.label)}</h2></div>
      <div class="detail-stats">
        <div class="stat lv-${lv}"><span class="label">Ma moyenne</span><b class="lv-text">${num(row.student)}</b></div>
        <div class="stat"><span class="label">Classe</span><b>${num(row.class_avg)}</b></div>
        <div class="stat"><span class="label">Plus basse</span><b>${num(row.min)}</b></div>
        <div class="stat"><span class="label">Plus haute</span><b>${num(row.max)}</b></div>
      </div>
      <p class="small text-2"><span class="legend-mark"></span>Objectif ${num(r.target)} : ${needed}.</p>
      <div class="chart-box" style="height:200px;margin-top:12px"><canvas id="detail-chart" role="img" aria-label="Évolution de la moyenne en ${esc(row.label)}"></canvas></div>
      <h3 style="margin:16px 0 8px">Notes · ${r.grades.length}</h3>
      <div class="detail-list">${grades}</div>
      ${next ? `<h3 style="margin:16px 0 4px">Prochains cours</h3>${next}` : ''}`);
    if (window.Chart) {
      detailChart?.destroy();
      detailChart = makeLineChart(document.getElementById('detail-chart'), r.evolution, r.target);
    }
  }

  // Graphiques : encre pour moi, gris pointillé pour la classe, trait d'objectif fin et sombre (signature)
  const chartFont = { family: '"Plex Mono", ui-monospace, monospace', size: 11 };
  function targetLine(target) {
    return {
      id: 'targetLine',
      afterDatasetsDraw(chart) {
        const y = chart.scales.y; if (!y || target == null) return;
        const { ctx, chartArea: a } = chart, py = y.getPixelForValue(target);
        if (py < a.top || py > a.bottom) return;
        ctx.save();
        ctx.strokeStyle = css('--mark') || '#171717'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(a.left, py + .5); ctx.lineTo(a.right, py + .5); ctx.stroke();
        ctx.fillStyle = css('--mark') || '#171717'; ctx.fillRect(a.right - 2, py - 8, 2, 16);
        ctx.font = `500 11px ${chartFont.family}`; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom';
        ctx.fillText(`objectif ${num(target)}`, a.left + 8, py - 4);
        ctx.restore();
      },
    };
  }
  function makeLineChart(canvas, ev, target) {
    const accent = css('--accent') || '#2348a8';
    return new Chart(canvas, {
      type: 'line',
      data: {
        labels: ev.labels,
        datasets: [
          { label: 'Ma moyenne', data: ev.student, borderColor: accent, backgroundColor: accent + '14', fill: 'origin', tension: .3, pointRadius: 2.5, pointHoverRadius: 5, pointBackgroundColor: accent, borderWidth: 2 },
          { label: 'Classe', data: ev.class, borderColor: '#a3a3a3', borderDash: [4, 4], tension: .3, pointRadius: 0, borderWidth: 1.5 },
        ],
      },
      options: {
        maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
        animation: matchMedia('(prefers-reduced-motion: reduce)').matches ? false : { duration: 600, easing: 'easeOutQuart' },
        plugins: { legend: { position: 'bottom', align: 'start', labels: { usePointStyle: true, boxWidth: 8, boxHeight: 8, color: '#525252', font: { family: '"Plex", sans-serif', size: 12 } } },
          tooltip: { backgroundColor: '#171717', titleFont: chartFont, bodyFont: chartFont, padding: 8, cornerRadius: 6,
            callbacks: { label: (c) => `${c.dataset.label} : ${num(c.parsed.y)}` } } },
        scales: {
          y: { suggestedMin: 6, suggestedMax: 20, border: { display: false }, grid: { color: 'rgba(23,23,23,.06)' }, ticks: { color: '#737373', font: chartFont } },
          x: { grid: { display: false }, border: { color: 'rgba(23,23,23,.14)' }, ticks: { color: '#737373', font: chartFont, maxRotation: 0, autoSkipPadding: 16 } },
        },
      },
      plugins: [targetLine(target)],
    });
  }

  // ---------------- Détail d'un cours (planning / accueil) ----------------
  async function showLesson(id) {
    openModal('<div class="empty"><span class="loader"></span></div>');
    let r;
    try { r = await api(`/api/lesson/${encodeURIComponent(id)}`); }
    catch (err) { openModal(`<div class="alert alert-error">${icon('alert')}<span>${esc(err.message)}</span></div>`); return; }
    const l = r.lesson;
    const content = l.content ? `<div class="session"><div class="session-title">${icon('file', 'ico-sm')}${esc(l.content.title || 'Contenu de la séance')}</div><div class="recap-desc">${esc(l.content.description)}</div></div>` : '';
    const hw = r.homework.map((h) => `<div class="session"><span class="tag ${h.is_test ? 'tag-test' : ''}">${h.is_test ? 'Contrôle' : 'À faire pour ce cours'}</span><div class="hw-desc" style="margin-top:8px">${esc(h.description)}</div></div>`).join('');
    const next = r.next.map((s) => `
      <div class="session">
        <div class="row-between" style="flex-wrap:wrap"><b style="font-weight:500">${esc(s.day_label)}</b><span class="meta">${esc(s.time)}</span></div>
        <div class="small text-2">${esc(s.room || '')}${s.teacher ? ' · ' + esc(s.teacher) : ''}${s.state_label ? ` <span class="state state-${s.state}">${esc(s.state_label)}</span>` : ''}</div>
        ${s.content ? `<div class="small" style="margin-top:8px;display:flex;gap:4px;align-items:center">${icon('file', 'ico-sm')}${esc(s.content.title)}</div>` : ''}
        ${s.homework.map((h) => `<div class="small" style="margin-top:8px">${h.is_test ? '<span class="tag tag-test">Contrôle</span> ' : '<span class="tag">À faire</span> '}${esc(h.description)}</div>`).join('')}
      </div>`).join('') || '<div class="empty">Aucune séance à venir connue.</div>';
    openModal(`
      <div class="detail-head"><span class="dot" style="background:${esc(l.color)};width:12px;height:12px"></span><h2>${esc(l.label)}</h2>
        ${l.state_label ? `<span class="state state-${l.state}">${esc(l.state_label)}</span>` : ''}</div>
      <p class="text-2" style="margin-bottom:16px">${esc(l.day_label)} · <span class="meta">${esc(l.time)}</span><br>${esc(l.room || 'Salle non précisée')}${l.teacher ? ' · ' + esc(l.teacher) : ''}${l.group ? ' · ' + esc(l.group) : ''}</p>
      ${l.memo ? `<div class="alert alert-warn">${icon('alert')}<span>${esc(l.memo)}</span></div>` : ''}
      ${content}${hw}
      <h3 style="margin:16px 0 8px">Prochaines séances</h3>${next}`);
  }

  document.addEventListener('click', (e) => {
    const g = e.target.closest('[data-subject-detail]');
    if (g) { showSubject(g.dataset.subjectDetail, g.dataset.period, g.dataset.grade); return; }
    const l = e.target.closest('[data-lesson]');
    if (l) showLesson(l.dataset.lesson);
  });
  // Clavier : Entrée / Espace sur les éléments cliquables non natifs
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const el = e.target.closest?.('[role="button"][data-subject-detail], [role="button"][data-lesson]');
    if (el && el === e.target) { e.preventDefault(); el.click(); }
  });

  // ---------------- PWA ----------------
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
  }

  return { api, esc, num, date, level, subject, icon, toast, openModal, closeModal, makeLineChart, targetLine, chartFont, showSubject, showLesson };
})();
