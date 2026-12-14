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
  function openModal(html, cls = '') {
    closeModal();
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.id = 'compModal';
    wrap.innerHTML = `<div class="modal ${cls}" role="dialog" aria-modal="true">${html}</div>`;
    wrap.addEventListener('click', e => { if (e.target === wrap) closeModal(); });
    document.body.appendChild(wrap);
    game.modalOpen = true;
    const first = wrap.querySelector('input');
    if (first) first.focus();
    return wrap;
  }

  function closeModal() {
    const m = $('compModal');
    if (m) { m.remove(); game.modalOpen = false; }
  }

  function showLogin() {
    if (!sb) { alert('El sistema de cuentas no está disponible ahora mismo.'); return; }
    const m = openModal(`
      <h3 class="modal-title">Entra para competir</h3>
      <p class="modal-text">Te enviamos un código a tu email. Sin contraseñas.</p>
      <form id="loginForm" class="modal-form">
        <input type="email" id="loginEmail" required placeholder="tu@email.com" autocomplete="email">
        <button class="btn-primary" type="submit">Enviarme el código</button>
      </form>
      <p class="modal-msg" id="loginMsg"></p>
      <button class="modal-close" type="button" aria-label="Cerrar">×</button>`);
    m.querySelector('.modal-close').onclick = closeModal;
    m.querySelector('#loginForm').onsubmit = async e => {
      e.preventDefault();
      const email = $('loginEmail').value.trim();
      const btn = m.querySelector('#loginForm button');
      btn.disabled = true;
      $('loginMsg').textContent = 'Enviando…';
      const { error } = await sb.auth.signInWithOtp({
        email, options: { emailRedirectTo: location.origin + location.pathname },
      });
      btn.disabled = false;
      if (error) { $('loginMsg').textContent = errorText(error); return; }
      showCode(email);
    };
  }

  function showCode(email) {
    const m = openModal(`
      <h3 class="modal-title">Revisa tu email</h3>
      <p class="modal-text">Escribe el código que te hemos enviado a <b>${escapeHtml(email)}</b>.</p>
      <form id="codeForm" class="modal-form">
        <input type="text" id="codeInput" required inputmode="numeric" autocomplete="one-time-code"
               pattern="[0-9]{6,10}" maxlength="10" placeholder="123456" class="code-input">
        <button class="btn-primary" type="submit">Entrar</button>
      </form>
      <p class="modal-msg" id="codeMsg"></p>
      <button class="btn-ghost-text" id="codeBack" type="button">Usar otro email</button>
      <button class="modal-close" type="button" aria-label="Cerrar">×</button>`);
    m.querySelector('.modal-close').onclick = closeModal;
    m.querySelector('#codeBack').onclick = showLogin;
    m.querySelector('#codeForm').onsubmit = async e => {
      e.preventDefault();
      $('codeMsg').textContent = 'Comprobando…';
      const token = $('codeInput').value.trim();
      const { data, error } = await sb.auth.verifyOtp({ email, token, type: 'email' });
      if (error) { $('codeMsg').textContent = 'Código incorrecto o caducado.'; return; }
      if ($('codeForm')) closeModal();
      if (!user || user.id !== data.user.id) await onSession(data.session);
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
      if (window.Ranking) Ranking.handleInvite();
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
    if (!user || !profile || !game.puzzle || game.practice) return;
    const { data, error } = await sb.rpc('start_puzzle', { p_date: game.puzzle.date });
    if (error) { console.warn('start_puzzle:', error.message); available = false; return; }
    available = true;
    startedAt = Date.parse(data);
    const { data: mine } = await sb.from('results').select('final_seconds, finished_at, gave_up, paused_seconds, paused_at')
      .eq('puzzle_date', game.puzzle.date).eq('user_id', user.id).maybeSingle();
    const pausedSec = (mine && mine.paused_seconds) || 0;
    if (mine && mine.paused_at && !mine.finished_at) {
      game.elapsed = Math.max(0, Math.floor((Date.parse(mine.paused_at) - startedAt) / 1000) - pausedSec);
      $('timer').textContent = fmt(game.elapsed);
      setPaused(true);
    } else {
      game.startTime = startedAt + pausedSec * 1000;
      if (game.paused) await sb.rpc('pause_puzzle', { p_date: game.puzzle.date });
    }
    if (mine && mine.finished_at) {
      game.solved = true;
      if (mine.final_seconds != null) $('timer').textContent = fmt(mine.final_seconds);
      showToast(mine.gave_up ? 'Hoy revelaste el crucigrama: no puntúas en el ranking.'
                             : `Ya has terminado el crucigrama de hoy: ${fmt(mine.final_seconds)}.`);
    }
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
    if (game.practice) { box.textContent = 'Modo práctica: este crucigrama no cuenta para el ranking.'; return; }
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
      ${me ? `<div class="victory-pos">Puesto <b>${me.pos}</b> de hoy</div>` : ''}
      <button class="btn-primary" id="shareBtn" type="button">Compartir resultado</button>
      <button class="btn-ghost-text" id="victoryRanking" type="button">Ver ranking</button>`;
    $('shareBtn').onclick = () => shareResult(finalSec, me ? me.pos : null);
    $('victoryRanking').onclick = () => {
      document.querySelector('.victory-overlay')?.remove();
      window.Ranking && Ranking.open();
    };
    window.Ranking && Ranking.refreshStats();
  }

  async function shareResult(sec, pos) {
    const d = new Date(game.puzzle.date + 'T12:00:00');
    const date = `${d.getDate()}/${d.getMonth() + 1}`;
    const text = `Crucigrama Diario ${date} · ${fmt(sec)}${pos ? ` · ${pos}.º de hoy` : ''}. ¿Me ganas?`;
    const url = location.origin + location.pathname;
    try {
      if (navigator.share) { await navigator.share({ text, url }); return; }
      await navigator.clipboard.writeText(`${text}\n${url}`);
      showToast('Resultado copiado. ¡Pégalo donde quieras!');
    } catch (e) { /* cancelled */ }
  }

  async function setPausedRemote(paused) {
    if (!user || !profile || !available || game.solved) return;
    const { error } = await sb.rpc(paused ? 'pause_puzzle' : 'resume_puzzle', { p_date: game.puzzle.date });
    if (error) console.warn('pause:', error.message);
  }

  async function giveUp() {
    if (!user || !profile || !available) return;
    const { error } = await sb.rpc('give_up_puzzle', { p_date: game.puzzle.date });
    if (error) console.warn('give_up_puzzle:', error.message);
  }

  // ---------- Init ----------
  async function init(gameState) {
    game = gameState;
    renderHeader();
    if (!window.supabase || !window.CRUCIGRAMA_CONFIG) { console.warn('Supabase not configured'); return; }
    const cfg = window.CRUCIGRAMA_CONFIG;
    sb = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey);
    if (window.Ranking) Ranking.refreshStats();
    const { data: { session } } = await sb.auth.getSession();
    await onSession(session);
    sb.auth.onAuthStateChange((event, s) => {
      if (event === 'SIGNED_IN' && s && (!user || user.id !== s.user.id)) onSession(s);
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
    if (user && profile && window.Ranking) Ranking.handleInvite();
  }

  return {
    init,
    onSolved,
    giveUp,
    setPaused: setPausedRemote,
    fmt,
    openModal,
    closeModal,
    showLogin,
    showNickname,
    errorText,
    get user() { return user; },
    get official() { return available; },
    get client() { return sb; },
    get profile() { return profile; },
  };
})();

window.Competition = Competition;
