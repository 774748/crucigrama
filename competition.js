// Accounts, official time and results (Supabase)

const Competition = (() => {
  let sb = null;
  let game = null;
  let user = null;
  let profile = null;
  let startedAt = null;
  let available = false;

  const $ = id => document.getElementById(id);

  function fmt(sec) {
    const m = Math.floor(sec / 60), s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function errorText(e) {
    const m = (e && e.message) || '';
    if (m.includes('profiles_nickname_key') || m.includes('duplicate')) return 'Ese apodo ya está cogido.';
    if (m.includes('check')) return 'El apodo debe tener 3–20 letras, números o _ (sin espacios).';
    if (m.includes('unknown puzzle')) return 'El ranking de este crucigrama aún no está disponible.';
    if (m.includes('wrong answer')) return 'La solución no coincide con la del servidor.';
    if (m.includes('rate limit')) return 'Demasiados intentos. Espera unos minutos.';
    return 'Algo ha fallado. Inténtalo de nuevo.';
  }

  // ---------- Modal ----------
  function openModal(html) {
    closeModal();
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.id = 'compModal';
    wrap.innerHTML = `<div class="modal" role="dialog" aria-modal="true">${html}</div>`;
    wrap.addEventListener('click', e => { if (e.target === wrap) closeModal(); });
    document.body.appendChild(wrap);
    game.paused = true;
    const first = wrap.querySelector('input');
    if (first) first.focus();
    return wrap;
  }

  function closeModal() {
    const m = $('compModal');
    if (m) { m.remove(); game.paused = false; }
  }

  function showLogin() {
    if (!sb) { alert('El sistema de cuentas no está disponible ahora mismo.'); return; }
    const m = openModal(`
      <h3 class="modal-title">Entra para competir</h3>
      <p class="modal-text">Te enviamos un enlace a tu email. Sin contraseñas.</p>
      <form id="loginForm" class="modal-form">
        <input type="email" id="loginEmail" required placeholder="tu@email.com" autocomplete="email">
        <button class="btn-primary" type="submit">Enviarme el enlace</button>
      </form>
      <p class="modal-msg" id="loginMsg"></p>
      <button class="modal-close" type="button" aria-label="Cerrar">×</button>`);
    m.querySelector('.modal-close').onclick = closeModal;
    m.querySelector('#loginForm').onsubmit = async e => {
      e.preventDefault();
      const email = $('loginEmail').value.trim();
      const msg = $('loginMsg');
      msg.textContent = 'Enviando…';
      const { error } = await sb.auth.signInWithOtp({
        email, options: { emailRedirectTo: location.origin + location.pathname },
      });
      msg.textContent = error ? errorText(error) : `Listo. Abre el enlace que te hemos enviado a ${email}.`;
    };
  }

  function showNickname() {
    const m = openModal(`
      <h3 class="modal-title">Elige tu apodo</h3>
      <p class="modal-text">Es el nombre que verán los demás en el ranking y en tus ligas.</p>
      <form id="nickForm" class="modal-form">
        <input type="text" id="nickInput" required minlength="3" maxlength="20" placeholder="Apodo" autocomplete="nickname">
        <button class="btn-primary" type="submit">Guardar</button>
      </form>
      <p class="modal-msg" id="nickMsg"></p>`);
    m.querySelector('#nickForm').onsubmit = async e => {
      e.preventDefault();
      const nickname = $('nickInput').value.trim();
      const { data, error } = await sb.from('profiles').insert({ id: user.id, nickname }).select().single();
      if (error) { $('nickMsg').textContent = errorText(error); return; }
      profile = data;
      closeModal();
      renderHeader();
      await startOfficial();
    };
  }

  function showAccountMenu() {
    const m = openModal(`
      <h3 class="modal-title">${escapeHtml(profile ? profile.nickname : user.email)}</h3>
      <p class="modal-text">${escapeHtml(user.email || '')}</p>
      <div class="modal-stats" id="myStats">Cargando estadísticas…</div>
      <button class="btn-ghost-text" id="logoutBtn" type="button">Cerrar sesión</button>
      <button class="modal-close" type="button" aria-label="Cerrar">×</button>`);
    m.querySelector('.modal-close').onclick = closeModal;
    m.querySelector('#logoutBtn').onclick = async () => {
      await sb.auth.signOut();
      location.reload();
    };
    loadStats();
  }

  async function loadStats() {
    const { data, error } = await sb.rpc('my_stats');
    const box = $('myStats');
    if (!box) return;
    if (error || !data || !data.length) { box.textContent = 'Sin estadísticas todavía.'; return; }
    const s = data[0];
    box.innerHTML = `
      <div><b>${s.played}</b><span>partidas</span></div>
      <div><b>${s.best_seconds != null ? fmt(s.best_seconds) : '—'}</b><span>mejor tiempo</span></div>
      <div><b>${s.avg_seconds != null ? fmt(s.avg_seconds) : '—'}</b><span>media</span></div>
      <div><b>${s.current_streak}</b><span>racha actual</span></div>
      <div><b>${s.max_streak}</b><span>mejor racha</span></div>`;
  }

  // ---------- Header ----------
  function renderHeader() {
    const btn = $('loginBtn');
    if (!btn) return;
    if (!user) { btn.textContent = 'Iniciar sesión'; btn.onclick = showLogin; return; }
    btn.textContent = profile ? profile.nickname : 'Mi cuenta';
    btn.onclick = profile ? showAccountMenu : showNickname;
  }

  // ---------- Official time ----------
  async function startOfficial() {
    if (!user || !profile || !game.puzzle) return;
    const { data, error } = await sb.rpc('start_puzzle', { p_date: game.puzzle.date });
    if (error) { console.warn('start_puzzle:', error.message); available = false; return; }
    available = true;
    startedAt = Date.parse(data);
    game.startTime = startedAt;
    const { data: mine } = await sb.from('results').select('final_seconds, finished_at')
      .eq('puzzle_date', game.puzzle.date).maybeSingle();
    if (mine && mine.finished_at) game.officialDone = mine.final_seconds;
  }

  function answerString() {
    const p = game.puzzle;
    let s = '';
    for (let r = 0; r < p.size; r++)
      for (let c = 0; c < p.size; c++)
        s += p.grid[r][c] === 1 ? '.' : (game.inputs[`${r},${c}`] || '?');
    return s.toUpperCase();
  }

  // Called by the victory screen. Fills #victoryOfficial.
  async function onSolved() {
    const box = $('victoryOfficial');
    if (!box) return;
    if (!user) {
      box.innerHTML = `Inicia sesión para guardar tu tiempo y entrar en el ranking.
        <button class="btn-primary" id="victoryLogin" type="button">Iniciar sesión</button>`;
      $('victoryLogin').onclick = () => { document.querySelector('.victory-overlay')?.remove(); showLogin(); };
      return;
    }
    if (!profile) { box.textContent = 'Elige un apodo para entrar en el ranking.'; return; }
    if (!available) { box.textContent = 'El ranking de este crucigrama aún no está disponible.'; return; }
    box.textContent = 'Guardando tu tiempo…';
    const { data: finalSec, error } = await sb.rpc('finish_puzzle', {
      p_date: game.puzzle.date, p_answer: answerString(), p_checks: game.checks, p_reveals: game.reveals,
    });
    if (error) { box.textContent = errorText(error); return; }
    const { data: rank } = await sb.rpc('global_day', { p_date: game.puzzle.date, p_limit: 3 });
    const me = (rank || []).find(r => r.is_me);
    const pen = game.checks * 30 + game.reveals * 60;
    box.innerHTML = `
      <div class="victory-time">${fmt(finalSec)}</div>
      <div class="victory-detail">Tiempo oficial${pen ? ` (incluye +${pen} s por ayudas)` : ''}</div>
      ${me ? `<div class="victory-pos">Puesto <b>${me.pos}</b> de hoy</div>` : ''}`;
  }

  // ---------- Init ----------
  async function init(gameState) {
    game = gameState;
    renderHeader();
    if (!window.supabase || !window.CRUCIGRAMA_CONFIG) { console.warn('Supabase not configured'); return; }
    const cfg = window.CRUCIGRAMA_CONFIG;
    sb = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey);
    const { data: { session } } = await sb.auth.getSession();
    await onSession(session);
    sb.auth.onAuthStateChange((event, s) => {
      if (event === 'SIGNED_IN' && (!user || user.id !== s.user.id)) onSession(s);
      if (event === 'SIGNED_OUT') { user = null; profile = null; renderHeader(); }
    });
  }

  async function onSession(session) {
    user = session ? session.user : null;
    profile = null;
    if (user) {
      const { data } = await sb.from('profiles').select('*').eq('id', user.id).maybeSingle();
      profile = data;
    }
    renderHeader();
    if (user && !profile) showNickname();
    else await startOfficial();
  }

  return {
    init,
    onSolved,
    get official() { return available; },
    get client() { return sb; },
    get profile() { return profile; },
  };
})();

window.Competition = Competition;
