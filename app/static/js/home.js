/* Accueil : programme du jour en direct, « À retenir », personnalisation */
(() => {
  const { api, esc, toast, openModal, closeModal } = PN;

  // ---------------- Programme du jour (mise à jour automatique) ----------------
  const list = document.getElementById('today-list');
  let program = null;
  const dataEl = document.getElementById('today-data');
  if (dataEl) program = JSON.parse(dataEl.textContent);

  function renderToday() {
    if (!list || !program) return;
    document.getElementById('today-label').textContent = program.label;
    const now = new Date();
    if (!program.lessons.length) { list.innerHTML = '<div class="empty">Pas de cours prévu 🎉</div>'; return; }
    list.innerHTML = program.lessons.map((l) => {
      const s = new Date(l.start), e = new Date(l.end);
      const isNow = program.is_today && s <= now && now < e && !l.cancelled;
      const isPast = program.is_today && e <= now;
      const mins = Math.round((s - now) / 60000);
      const soon = program.is_today && mins > 0 && mins <= 60 ? `<span class="now-badge">dans ${mins} min</span>` : '';
      const left = isNow ? `<span class="now-badge">En cours · fin dans ${Math.max(1, Math.round((e - now) / 60000))} min</span>` : '';
      return `<div class="tl-item${isNow ? ' now' : ''}${isPast ? ' past' : ''}${l.cancelled ? ' cancelled' : ''}" data-lesson="${esc(l.id)}" style="--subj:${esc(l.color)}">
        <div class="tl-time">${esc(l.hstart)}<small>${esc(l.hend)}</small></div>
        <div class="tl-bar"></div>
        <div><div class="tl-subject">${esc(l.label)}</div>
          <div class="tl-sub">${esc(l.room || '')}${l.teacher ? ' · ' + esc(l.teacher) : ''}
            ${l.state_label ? `<span class="state state-${l.state}">${esc(l.state_label)}</span>` : ''}${left}${soon}</div></div>
      </div>`;
    }).join('');
  }
  renderToday();
  setInterval(renderToday, 30000); // statut « en cours » rafraîchi toutes les 30 s
  setInterval(async () => {        // données rechargées toutes les 5 min
    try { const r = await api('/api/today'); program = r.program; renderToday(); } catch (e) { /* hors ligne */ }
  }, 5 * 60000);

  // ---------------- À retenir ----------------
  const memoForm = document.getElementById('memo-form');
  memoForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = new FormData(memoForm);
    try {
      await api('/api/memos', { method: 'POST', body: { text: f.get('text'), due: f.get('due') || null, color: f.get('color') } });
      location.reload();
    } catch (err) { toast(err.message); }
  });
  document.getElementById('memos')?.addEventListener('click', async (e) => {
    const memo = e.target.closest('[data-memo]');
    if (!memo) return;
    const id = memo.dataset.memo;
    if (e.target.closest('[data-memo-del]')) {
      await api(`/api/memos/${id}`, { method: 'DELETE' }); memo.remove();
    } else if (e.target.closest('[data-memo-done]')) {
      const done = !memo.classList.contains('done');
      await api(`/api/memos/${id}`, { method: 'PATCH', body: { done } });
      memo.classList.toggle('done', done);
      e.target.textContent = done ? 'Rétablir' : '✓ Fait';
    }
  });

  // ---------------- Personnalisation ----------------
  document.getElementById('customize-btn')?.addEventListener('click', () => {
    openModal(document.getElementById('customize-tpl').innerHTML);
    const wl = document.getElementById('widget-list');
    let dragged = null;
    wl.addEventListener('dragstart', (e) => { dragged = e.target.closest('.sortable-item'); dragged?.classList.add('dragging'); });
    wl.addEventListener('dragend', () => { dragged?.classList.remove('dragging'); dragged = null; });
    wl.addEventListener('dragover', (e) => {
      e.preventDefault();
      const after = [...wl.querySelectorAll('.sortable-item:not(.dragging)')].find((el) => e.clientY < el.getBoundingClientRect().top + el.offsetHeight / 2);
      if (dragged) after ? wl.insertBefore(dragged, after) : wl.appendChild(dragged);
    });
    // Tactile : boutons monter / descendre par appui long non supporté -> petites flèches
    wl.querySelectorAll('.sortable-item').forEach((item) => {
      const up = document.createElement('button'); up.type = 'button'; up.className = 'icon-btn'; up.textContent = '↑'; up.style.cssText = 'width:30px;height:30px';
      up.onclick = () => { const p = item.previousElementSibling; if (p) wl.insertBefore(item, p); };
      item.appendChild(up);
    });
    document.getElementById('c-save').addEventListener('click', async () => {
      const widgets = [...wl.querySelectorAll('.sortable-item')].filter((el) => el.querySelector('input').checked).map((el) => el.dataset.key);
      const accent = document.querySelector('#c-accent input:checked')?.value;
      try {
        await api('/api/settings/home', { method: 'POST', body: {
          widgets, grades_count: document.getElementById('c-grades').value, homework_days: document.getElementById('c-days').value,
          glow: document.getElementById('c-glow').checked, compact: document.getElementById('c-compact').checked, accent,
        } });
        closeModal(); location.reload();
      } catch (err) { toast(err.message); }
    });
  });
})();
