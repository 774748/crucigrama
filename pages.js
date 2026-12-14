// Rules and archive

const Pages = (() => {
  const C = () => window.Competition;
  const $ = id => document.getElementById(id);
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

  function modal(html) {
    const m = C().openModal(`<button class="modal-close" type="button" aria-label="Cerrar">×</button>${html}`, 'modal-wide');
    m.querySelector('.modal-close').onclick = C().closeModal;
    return m;
  }

  function openRules() {
    modal(`
      <h3 class="modal-title">Reglas</h3>
      <div class="rules">
        <h4>El juego</h4>
        <p>Cada mañana a las 06:00 sale un crucigrama nuevo, el mismo para todos. Rellena todas las casillas: cuando todo esté bien, el crucigrama se da por resuelto solo.</p>
        <p>Las palabras marcadas con <b>(inv)</b> se escriben al revés.</p>
        <h4>Cómo moverte</h4>
        <ul>
          <li>Pulsa una casilla para seleccionarla; vuelve a pulsarla para cambiar entre horizontal y vertical.</li>
          <li>Flechas para moverte, <b>Enter</b> o <b>Tab</b> para pasar a la siguiente palabra (con Mayúsculas, a la anterior).</li>
          <li>Al escribir la última letra de una palabra saltas a la siguiente.</li>
        </ul>
        <h4>Tiempo y ayudas</h4>
        <ul>
          <li><b>Comprobar</b> (palabra o todo): +30 s cada vez.</li>
          <li><b>Revelar</b> letra o palabra: +60 s por letra revelada.</li>
          <li><b>Revelar todo</b>: ese día no puntúas.</li>
          <li><b>Pausar</b> detiene el cronómetro y oculta el crucigrama.</li>
        </ul>
        <h4>Ranking y ligas</h4>
        <ul>
          <li>Inicia sesión para guardar tu tiempo y aparecer en el ranking del día.</li>
          <li>Crea una liga y comparte el enlace con tus amigos. Cada día se reparten puntos por puesto (10, 8, 6, 5, 4, 3, 2, 1) y la semana empieza el lunes.</li>
        </ul>
        <h4>Archivo</h4>
        <p>Puedes jugar los crucigramas de días anteriores en modo práctica: no cuentan para el ranking.</p>
      </div>`);
  }

  async function openArchive() {
    const m = modal(`
      <h3 class="modal-title">Archivo</h3>
      <p class="modal-text">Crucigramas anteriores, en modo práctica (no cuentan para el ranking).</p>
      <div class="archive-list" id="archiveList"><p class="rk-empty">Cargando…</p></div>`);
    let dates = [];
    try {
      const res = await fetch('archive/index.json?v=' + Date.now());
      dates = res.ok ? await res.json() : [];
    } catch (e) { dates = []; }
    const today = typeof state !== 'undefined' && state.puzzle && !state.practice ? state.puzzle.date : null;
    dates = dates.filter(d => d !== today);
    const box = $('archiveList');
    if (!box) return;
    box.innerHTML = dates.length
      ? dates.map(d => `<a class="archive-item" href="${location.pathname}?fecha=${d}">${escapeHtml(cap(formatDate(new Date(d + 'T12:00:00'))))}</a>`).join('')
      : '<p class="rk-empty">Todavía no hay crucigramas anteriores.</p>';
  }

  function setup() {
    document.querySelectorAll('a').forEach(a => {
      const t = a.textContent.trim();
      if (t === 'Reglas') a.addEventListener('click', e => { e.preventDefault(); openRules(); });
      if (t === 'Archivo') a.addEventListener('click', e => { e.preventDefault(); openArchive(); });
      if (t === 'Hoy') a.setAttribute('href', location.pathname);
    });
  }

  return { setup, openRules, openArchive };
})();

window.Pages = Pages;
