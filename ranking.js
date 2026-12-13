// Global ranking, leagues and hero stats

const Ranking = (() => {
  const C = () => window.Competition;
  const sb = () => C() && C().client;
  const $ = id => document.getElementById(id);
  const esc = s => escapeHtml(String(s ?? ''));
  const today = () => (typeof state !== 'undefined' && state.puzzle) ? state.puzzle.date : null;

  const INVITE_KEY = 'crucigrama_invite';

  function fmtOrDash(sec) { return sec == null ? '—' : C().fmt(sec); }

  // ---------- Hero stats ----------
  async function refreshStats() {
    if (!sb() || !today()) return;
    const { data } = await sb().rpc('day_stats', { p_date: today() });
    const s = data && data[0];
    if (!s) return;
    $('statPlayers').textContent = s.players || '0';
    $('statAvg').textContent = fmtOrDash(s.avg_seconds);
    $('statBest').textContent = fmtOrDash(s.best_seconds);
  }

  // ---------- Modal shell ----------
  function open(tab = 'today') {
    if (!sb()) { alert('El ranking no está disponible ahora mismo.'); return; }
    const m = C().openModal(`
      <button class="modal-close" type="button" aria-label="Cerrar">×</button>
      <h3 class="modal-title">Ranking</h3>
      <div class="rk-tabs" role="tablist">
        <button class="rk-tab" data-tab="today" type="button">Hoy</button>
        <button class="rk-tab" data-tab="leagues" type="button">Mis ligas</button>
      </div>
      <div class="rk-body" id="rkBody"></div>`, 'modal-wide');
    m.querySelector('.modal-close').onclick = C().closeModal;
    m.querySelectorAll('.rk-tab').forEach(b => b.onclick = () => showTab(b.dataset.tab));
    if (tab) showTab(tab);
  }

  function showTab(tab) {
    document.querySelectorAll('.rk-tab').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
    if (tab === 'today') renderToday();
    else renderLeagues();
  }

  function table(rows, cols) {
    if (!rows || !rows.length) return '<p class="rk-empty">Todavía no hay nadie aquí.</p>';
    return `<table class="rk-table"><thead><tr>${cols.map(c => `<th>${c.label}</th>`).join('')}</tr></thead><tbody>
      ${rows.map(r => `<tr class="${r.is_me ? 'me' : ''}">${cols.map(c => `<td>${c.get(r)}</td>`).join('')}</tr>`).join('')}
    </tbody></table>`;
  }

  // ---------- Global ----------
  async function renderToday() {
    const body = $('rkBody');
    body.innerHTML = '<p class="rk-empty">Cargando…</p>';
    const { data, error } = await sb().rpc('global_day', { p_date: today(), p_limit: 100 });
    if (!$('rkBody')) return;
    if (error) { body.innerHTML = '<p class="rk-empty">No se ha podido cargar el ranking.</p>'; return; }
    body.innerHTML = table(data, [
      { label: '#', get: r => r.pos },
      { label: 'Jugador', get: r => esc(r.nickname) },
      { label: 'Tiempo', get: r => C().fmt(r.final_seconds) },
    ]) + (C().user ? '' : `<div class="rk-cta">Inicia sesión para aparecer en el ranking.
      <button class="btn-primary" id="rkLogin" type="button">Iniciar sesión</button></div>`);
    if ($('rkLogin')) $('rkLogin').onclick = C().showLogin;
  }

  // ---------- Leagues list ----------
  async function renderLeagues() {
    const body = $('rkBody');
    if (!C().user) {
      body.innerHTML = `<div class="rk-cta">Las ligas son para competir con tus amigos y familia. Inicia sesión para crear una o unirte.
        <button class="btn-primary" id="rkLogin" type="button">Iniciar sesión</button></div>`;
      $('rkLogin').onclick = C().showLogin;
      return;
    }
    if (!C().profile) { C().showNickname(); return; }
    body.innerHTML = '<p class="rk-empty">Cargando…</p>';
    const { data, error } = await sb().rpc('my_leagues');
    if (!$('rkBody')) return;
    if (error) { body.innerHTML = '<p class="rk-empty">No se han podido cargar tus ligas.</p>'; return; }
    body.innerHTML = `
      <div class="lg-list">
        ${(data || []).map(l => `
          <button class="lg-card" data-id="${l.id}" type="button">
            <span class="lg-name">${esc(l.name)}</span>
            <span class="lg-meta">${l.members} ${l.members === 1 ? 'miembro' : 'miembros'} · código ${esc(l.code)}</span>
          </button>`).join('') || '<p class="rk-empty">Aún no estás en ninguna liga.</p>'}
      </div>
      <form class="lg-form" id="lgCreate">
        <input type="text" id="lgName" required minlength="3" maxlength="30" placeholder="Nombre de la nueva liga">
        <button class="btn-primary" type="submit">Crear liga</button>
      </form>
      <form class="lg-form" id="lgJoin">
        <input type="text" id="lgCode" required minlength="6" maxlength="6" placeholder="Código de 6 letras" class="lg-code-input">
        <button class="btn-primary" type="submit">Unirme</button>
      </form>
      <p class="modal-msg" id="lgMsg"></p>`;
    body.querySelectorAll('.lg-card').forEach(b => {
      const l = data.find(x => x.id === b.dataset.id);
      b.onclick = () => renderLeague(l);
    });
    $('lgCreate').onsubmit = async e => {
      e.preventDefault();
      const { data: res, error: err } = await sb().rpc('create_league', { p_name: $('lgName').value.trim() });
      if (err) { $('lgMsg').textContent = leagueError(err); return; }
      renderLeague({ id: res[0].id, name: $('lgName').value.trim(), code: res[0].code, members: 1, is_owner: true });
    };
    $('lgJoin').onsubmit = async e => {
      e.preventDefault();
      await joinByCode($('lgCode').value);
    };
  }

  function leagueError(e) {
    const m = (e && e.message) || '';
    if (m.includes('league not found')) return 'No hay ninguna liga con ese código.';
    if (m.includes('league full')) return 'Esa liga está llena (máximo 50).';
    if (m.includes('too many')) return 'Ya has creado el máximo de 10 ligas.';
    if (m.includes('check')) return 'El nombre debe tener entre 3 y 30 caracteres.';
    return C().errorText(e);
  }

  async function joinByCode(code) {
    const { data, error } = await sb().rpc('join_league', { p_code: code.trim().toUpperCase() });
    if (error) {
      if ($('lgMsg')) $('lgMsg').textContent = leagueError(error);
      else showToast(leagueError(error));
      return false;
    }
    const { data: all } = await sb().rpc('my_leagues');
    const l = (all || []).find(x => x.id === data[0].id) || { id: data[0].id, name: data[0].name, code, members: 0 };
    if (!$('rkBody')) open(null);
    renderLeague(l);
    return true;
  }

  // ---------- One league ----------
  function inviteLink(code) {
    return `${location.origin}${location.pathname}?liga=${code}`;
  }

  function renderLeague(l, tab = 'day') {
    const body = $('rkBody');
    document.querySelectorAll('.rk-tab').forEach(b => b.classList.toggle('active', b.dataset.tab === 'leagues'));
    body.innerHTML = `
      <button class="btn-ghost-text" id="lgBack" type="button">← Mis ligas</button>
      <h4 class="lg-title">${esc(l.name)}</h4>
      <div class="lg-invite">
        <span>Invita con el código <b>${esc(l.code)}</b></span>
        <button class="btn-ghost-text" id="lgCopy" type="button">Copiar enlace de invitación</button>
      </div>
      <div class="rk-tabs rk-subtabs">
        <button class="rk-tab" data-sub="day" type="button">Hoy</button>
        <button class="rk-tab" data-sub="week" type="button">Semana</button>
        <button class="rk-tab" data-sub="all" type="button">Histórico</button>
      </div>
      <div id="lgTable"><p class="rk-empty">Cargando…</p></div>
      <button class="btn-ghost-text lg-leave" id="lgLeave" type="button">Salir de la liga</button>`;
    $('lgBack').onclick = renderLeagues;
    $('lgCopy').onclick = async () => {
      const text = `¡Únete a mi liga "${l.name}" en Crucigrama Diario! ${inviteLink(l.code)}`;
      try {
        if (navigator.share) await navigator.share({ text });
        else { await navigator.clipboard.writeText(text); showToast('Enlace copiado.'); }
      } catch (e) { /* cancelled */ }
    };
    $('lgLeave').onclick = async () => {
      if (!confirm(`¿Salir de "${l.name}"?`)) return;
      await sb().rpc('leave_league', { p_league: l.id });
      renderLeagues();
    };
    body.querySelectorAll('[data-sub]').forEach(b => b.onclick = () => loadLeagueTable(l, b.dataset.sub));
    loadLeagueTable(l, tab);
  }

  async function loadLeagueTable(l, sub) {
    document.querySelectorAll('[data-sub]').forEach(b => b.classList.toggle('active', b.dataset.sub === sub));
    const box = $('lgTable');
    box.innerHTML = '<p class="rk-empty">Cargando…</p>';
    let res, cols;
    if (sub === 'day') {
      res = await sb().rpc('league_day', { p_league: l.id, p_date: today() });
      cols = [
        { label: '#', get: r => r.pos },
        { label: 'Jugador', get: r => esc(r.nickname) },
        { label: 'Tiempo', get: r => C().fmt(r.final_seconds) },
        { label: 'Penalización', get: r => (r.checks || r.reveals) ? `+${r.checks * 30 + r.reveals * 60} s` : '—' },
      ];
    } else if (sub === 'week') {
      res = await sb().rpc('league_week', { p_league: l.id, p_date: today() });
      cols = [
        { label: '#', get: r => r.pos },
        { label: 'Jugador', get: r => esc(r.nickname) },
        { label: 'Puntos', get: r => r.points },
        { label: 'Días', get: r => r.days_played },
      ];
    } else {
      res = await sb().rpc('league_alltime', { p_league: l.id });
      cols = [
        { label: 'Jugador', get: r => esc(r.nickname) },
        { label: 'Victorias', get: r => r.wins },
        { label: 'Jugados', get: r => r.played },
        { label: 'Mejor', get: r => fmtOrDash(r.best_seconds) },
        { label: 'Media', get: r => fmtOrDash(r.avg_seconds) },
      ];
    }
    if (!$('lgTable')) return;
    box.innerHTML = res.error ? '<p class="rk-empty">No se ha podido cargar.</p>' : table(res.data, cols)
      + (sub === 'week' ? '<p class="rk-note">Puntos por puesto cada día: 10, 8, 6, 5, 4, 3, 2, 1. La semana empieza el lunes.</p>' : '');
  }

  // ---------- Invite links (?liga=CODE) ----------
  function captureInvite() {
    const code = new URLSearchParams(location.search).get('liga');
    if (!code) return;
    try { sessionStorage.setItem(INVITE_KEY, code.toUpperCase()); } catch (e) { /* ignore */ }
    history.replaceState(null, '', location.pathname);
    window.__pendingInvite = code.toUpperCase();
  }

  function pendingInvite() {
    let code = window.__pendingInvite;
    try { code = code || sessionStorage.getItem(INVITE_KEY); } catch (e) { /* ignore */ }
    return code;
  }

  function clearInvite() {
    window.__pendingInvite = null;
    try { sessionStorage.removeItem(INVITE_KEY); } catch (e) { /* ignore */ }
  }

  async function handleInvite() {
    const code = pendingInvite();
    if (!code || !C().profile) return;
    clearInvite();
    await joinByCode(code);
  }

  function inviteBanner() {
    const code = pendingInvite();
    if (!code || C().user) return;
    showToast('Te han invitado a una liga: inicia sesión para unirte.');
  }

  function setup() {
    captureInvite();
    document.querySelectorAll('a').forEach(a => {
      if (a.textContent.trim() === 'Ranking') a.addEventListener('click', e => { e.preventDefault(); open(); });
    });
    setTimeout(inviteBanner, 1500);
  }

  return { open, refreshStats, handleInvite, setup };
})();

window.Ranking = Ranking;
