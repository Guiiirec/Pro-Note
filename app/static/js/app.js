/* ProNote+ — scripts communs */
const PN = (() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;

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
  function openModal(html) {
    document.getElementById('modal-body').innerHTML = html;
    modal.hidden = false; document.body.style.overflow = 'hidden';
  }
  function closeModal() { modal.hidden = true; document.body.style.overflow = ''; window.dispatchEvent(new Event('modalclose')); }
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
    try { await api('/api/refresh', { method: 'POST' }); toast('Données mises à jour ✓'); setTimeout(() => location.reload(), 400); }
    catch (err) { toast(err.message, 4000); btn.classList.remove('spin'); btn.disabled = false; }
  });

  // ---------------- Devoirs : cocher ----------------
  document.addEventListener('click', async (e) => {
    const chk = e.target.closest('.hw-check');
    if (!chk) return;
    e.stopPropagation();
    const on = !chk.classList.contains('on');
    chk.classList.toggle('on', on);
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
    catch (err) { openModal(`<div class="alert alert-error">${esc(err.message)}</div>`); return; }
    const row = r.row, lv = r.level;
    const grades = r.grades.map((g) => {
      const glv = level(g.value20, r.target);
      const hl = g.id === gradeId ? ' style="box-shadow:inset 0 0 0 2px var(--accent)"' : '';
      return `<div class="detail-grade lv-${glv}"${hl}>
        <div><b class="lv-text">${esc(g.raw)}</b><span class="muted">/${num(g.out_of)}</span> · coef ${num(g.coef)}<br><span class="muted">${esc(g.comment || 'Évaluation')}</span></div>
        <div style="text-align:right" class="small">${date(g.date)}<br><span class="muted">Classe ${num(g.class_avg)} · min ${num(g.min)} · max ${num(g.max)}</span></div>
      </div>`;
    }).join('') || '<div class="empty">Aucune note</div>';
    const needed = r.needed > 20 ? 'objectif hors d’atteinte en un contrôle'
      : r.needed <= 0 ? 'objectif déjà assuré 🎉' : `${num(r.needed)}/20 au prochain contrôle (coef 1)`;
    const next = (r.next || []).map((s) => `<div class="small">📅 ${date(s.start)} · ${esc(s.hstart)} ${s.state_label ? `<span class="state state-${s.state}">${esc(s.state_label)}</span>` : ''}</div>`).join('');
    openModal(`
      <div class="detail-head lv-${lv}"><span class="dot" style="background:${esc(row.color)};width:14px;height:14px"></span><h2>${esc(row.label)}</h2></div>
      <div class="detail-stats">
        <div class="stat lv-${lv}"><b class="lv-text">${num(row.student)}</b><span>Ma moyenne</span></div>
        <div class="stat"><b>${num(row.class_avg)}</b><span>Moy. classe</span></div>
        <div class="stat"><b>${num(row.min)}</b><span>Plus basse</span></div>
        <div class="stat"><b>${num(row.max)}</b><span>Plus haute</span></div>
      </div>
      <p class="small muted">🎯 Objectif ${num(r.target)} : il te faut ${needed}.</p>
      <div class="chart-box" style="height:200px"><canvas id="detail-chart"></canvas></div>
      <h3 style="margin:16px 0 8px">Notes (${r.grades.length})</h3>
      <div class="detail-list">${grades}</div>
      ${next ? `<h3 style="margin:16px 0 8px">Prochains cours</h3>${next}` : ''}`);
    if (window.Chart) {
      detailChart?.destroy();
      detailChart = makeLineChart(document.getElementById('detail-chart'), r.evolution, r.target);
    }
  }

  function makeLineChart(canvas, ev, target) {
    const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#4f6bed';
    return new Chart(canvas, {
      type: 'line',
      data: {
        labels: ev.labels,
        datasets: [
          { label: 'Ma moyenne', data: ev.student, borderColor: accent, backgroundColor: accent + '22', fill: true, tension: .35, pointRadius: 3, borderWidth: 2.5 },
          { label: 'Classe', data: ev.class, borderColor: '#9aa1b2', borderDash: [5, 4], tension: .35, pointRadius: 0, borderWidth: 2 },
          { label: 'Objectif', data: ev.labels.map(() => target), borderColor: '#1f9d63', borderWidth: 1.5, pointRadius: 0, borderDash: [2, 3] },
        ],
      },
      options: {
        maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
          tooltip: { callbacks: { label: (c) => `${c.dataset.label} : ${num(c.parsed.y)}` } } },
        scales: { y: { suggestedMin: 6, suggestedMax: 20, grid: { color: '#eef0f5' } }, x: { grid: { display: false } } },
      },
    });
  }

  // ---------------- Détail d'un cours (planning / accueil) ----------------
  async function showLesson(id) {
    openModal('<div class="empty"><span class="loader"></span></div>');
    let r;
    try { r = await api(`/api/lesson/${encodeURIComponent(id)}`); }
    catch (err) { openModal(`<div class="alert alert-error">${esc(err.message)}</div>`); return; }
    const l = r.lesson;
    const content = l.content ? `<div class="session"><b>📘 ${esc(l.content.title || 'Contenu de la séance')}</b><div class="recap-desc">${esc(l.content.description)}</div></div>` : '';
    const hw = r.homework.map((h) => `<div class="session"><span class="pill ${h.is_test ? 'pill-test' : ''}">${h.is_test ? 'Contrôle' : 'À faire pour ce cours'}</span><div class="hw-desc" style="margin-top:6px">${esc(h.description)}</div></div>`).join('');
    const next = r.next.map((s) => `
      <div class="session">
        <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><b>${esc(s.day_label)} · ${esc(s.time)}</b>${s.state_label ? `<span class="state state-${s.state}">${esc(s.state_label)}</span>` : ''}</div>
        <div class="small muted">${esc(s.room || '')} ${s.teacher ? '· ' + esc(s.teacher) : ''}</div>
        ${s.content ? `<div class="small" style="margin-top:6px">📘 ${esc(s.content.title)}</div>` : ''}
        ${s.homework.map((h) => `<div class="small" style="margin-top:6px">${h.is_test ? '🔴 <b>Contrôle</b> : ' : '📝 '}${esc(h.description)}</div>`).join('')}
      </div>`).join('') || '<div class="empty">Aucune séance à venir connue.</div>';
    openModal(`
      <div class="detail-head"><span class="dot" style="background:${esc(l.color)};width:14px;height:14px"></span><h2>${esc(l.label)}</h2>
        ${l.state_label ? `<span class="state state-${l.state}">${esc(l.state_label)}</span>` : ''}</div>
      <p class="muted" style="margin-top:-6px">${esc(l.day_label)} · ${esc(l.time)}<br>${esc(l.room || 'Salle non précisée')} ${l.teacher ? '· ' + esc(l.teacher) : ''}${l.group ? ' · ' + esc(l.group) : ''}</p>
      ${l.memo ? `<div class="alert alert-warn">${esc(l.memo)}</div>` : ''}
      ${content}${hw}
      <h3 style="margin:18px 0 10px">Prochaines séances</h3>${next}`);
  }

  document.addEventListener('click', (e) => {
    const g = e.target.closest('[data-subject-detail]');
    if (g) { showSubject(g.dataset.subjectDetail, g.dataset.period, g.dataset.grade); return; }
    const l = e.target.closest('[data-lesson]');
    if (l) showLesson(l.dataset.lesson);
  });

  // ---------------- PWA ----------------
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
  }

  return { api, esc, num, date, level, subject, toast, openModal, closeModal, makeLineChart, showSubject, showLesson };
})();
