// ============================================
// CRUCIGRAMA DIARIO — carga puzzle.json e interactúa
// ============================================

const state = {
  puzzle: null,
  cells: [],
  inputs: {},
  active: { row: 0, col: 0, dir: 'across' },
  paused: false,
  startTime: Date.now(),
  elapsed: 0,
  cellToEntries: {},
  practice: false,
  checks: 0,
  reveals: 0,
  solved: false,
};

const MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
const DIAS = ['domingo','lunes','martes','miércoles','jueves','viernes','sábado'];

function formatDate(d) {
  return `${DIAS[d.getDay()]}, ${d.getDate()} de ${MESES[d.getMonth()]} de ${d.getFullYear()}`;
}

function nextPuzzleCountdown() {
  const now = new Date();
  const next = new Date(now);
  next.setHours(6, 0, 0, 0);
  if (now.getHours() >= 6) next.setDate(next.getDate() + 1);
  const diff = next - now;
  const h = String(Math.floor(diff / 3600000)).padStart(2, '0');
  const m = String(Math.floor((diff % 3600000) / 60000)).padStart(2, '0');
  const s = String(Math.floor((diff % 60000) / 1000)).padStart(2, '0');
  return `${h}:${m}:${s}`;
}

// ---------- CARGA ----------
async function loadPuzzle() {
  try {
    const fecha = new URLSearchParams(location.search).get('fecha');
    const archived = fecha && /^\d{4}-\d{2}-\d{2}$/.test(fecha);
    const res = await fetch((archived ? `archive/${fecha}.json` : 'puzzle.json') + '?v=' + Date.now());
    state.practice = !!archived;
    if (!res.ok) throw new Error();
    state.puzzle = await res.json();
    console.log('Puzzle cargado:', {
      size: state.puzzle.size,
      gridRows: state.puzzle.grid.length,
      gridCols: state.puzzle.grid[0]?.length,
      across: state.puzzle.across.length,
      down: state.puzzle.down.length,
    });
    return true;
  } catch (e) {
    console.error('Error cargando puzzle:', e);
    showError('No se pudo cargar el crucigrama del día. Comprueba que existe puzzle.json.');
    return false;
  }
}

function showError(msg) {
  const grid = document.getElementById('crosswordGrid');
  grid.innerHTML = `<div style="grid-column:1/-1;padding:60px 20px;text-align:center;color:var(--ink-soft);font-style:italic;font-family:var(--serif);">${msg}</div>`;
  grid.style.gridTemplateColumns = '1fr';
  grid.style.aspectRatio = 'auto';
}

// ---------- REJILLA ----------
function buildGrid() {
  const grid = document.getElementById('crosswordGrid');
  const { size, grid: gridBin } = state.puzzle;
  grid.style.gridTemplateColumns = `repeat(${size}, 1fr)`;
  grid.style.gridTemplateRows = `repeat(${size}, 1fr)`;
  grid.innerHTML = '';
  state.cells = [];

  const numbers = {};
  for (const e of state.puzzle.across) numbers[`${e.row},${e.col}`] = e.number;
  for (const e of state.puzzle.down)   numbers[`${e.row},${e.col}`] = e.number;

  state.cellToEntries = {};
  for (const e of state.puzzle.across) {
    for (let i = 0; i < e.length; i++) {
      const k = `${e.row},${e.col + i}`;
      if (!state.cellToEntries[k]) state.cellToEntries[k] = {};
      state.cellToEntries[k].across = e;
    }
  }
  for (const e of state.puzzle.down) {
    for (let i = 0; i < e.length; i++) {
      const k = `${e.row + i},${e.col}`;
      if (!state.cellToEntries[k]) state.cellToEntries[k] = {};
      state.cellToEntries[k].down = e;
    }
  }

  for (let r = 0; r < size; r++) {
    state.cells[r] = [];
    for (let c = 0; c < size; c++) {
      const isBlack = gridBin[r][c] === 1;
      const cell = document.createElement('div');
      cell.className = 'cell' + (isBlack ? ' black' : '');
      cell.dataset.row = r;
      cell.dataset.col = c;

      if (!isBlack) {
        const k = `${r},${c}`;
        if (numbers[k]) {
          const n = document.createElement('span');
          n.className = 'cell-num';
          n.textContent = numbers[k];
          cell.appendChild(n);
        }
        const letter = document.createElement('span');
        letter.className = 'cell-letter';
        cell.appendChild(letter);
        cell.addEventListener('click', () => selectCell(r, c));
      }

      grid.appendChild(cell);
      state.cells[r][c] = cell;
    }
  }

  // FORZAR rejilla cuadrada por JS: medir el ancho y aplicar esa altura
  sizeGridSquare();
  window.addEventListener('resize', sizeGridSquare);

  // Selección inicial: primera entrada horizontal
  if (state.puzzle.across.length > 0) {
    const e = state.puzzle.across[0];
    state.active.dir = 'across';
    selectCell(e.row, e.col);
  }
}

function sizeGridSquare() {
  const grid = document.getElementById('crosswordGrid');
  if (!grid) return;
  // Hacemos altura = ancho
  const w = grid.clientWidth;
  if (w > 0) {
    grid.style.height = w + 'px';
  }
}

// ---------- INTERACCIÓN ----------
function selectCell(r, c, toggle = true) {
  if (state.puzzle.grid[r][c] === 1) return;

  if (toggle && state.active.row === r && state.active.col === c) {
    state.active.dir = state.active.dir === 'across' ? 'down' : 'across';
  }
  state.active.row = r;
  state.active.col = c;

  const entries = state.cellToEntries[`${r},${c}`] || {};
  if (!entries[state.active.dir]) {
    state.active.dir = state.active.dir === 'across' ? 'down' : 'across';
  }

  document.querySelectorAll('.cell.active, .cell.highlight').forEach(el => {
    el.classList.remove('active', 'highlight');
  });
  state.cells[r][c].classList.add('active');

  const entry = entries[state.active.dir];
  if (entry) {
    if (state.active.dir === 'across') {
      for (let i = 0; i < entry.length; i++) {
        if (entry.col + i !== c) state.cells[entry.row][entry.col + i].classList.add('highlight');
      }
    } else {
      for (let i = 0; i < entry.length; i++) {
        if (entry.row + i !== r) state.cells[entry.row + i][entry.col].classList.add('highlight');
      }
    }
  }

  updateActiveClue();
  highlightActiveClueInList();
}

function updateActiveClue() {
  const tag = document.querySelector('.active-clue-tag');
  const text = document.querySelector('.active-clue-text');
  const entries = state.cellToEntries[`${state.active.row},${state.active.col}`] || {};
  const entry = entries[state.active.dir];
  if (!entry) { tag.textContent = '—'; text.textContent = ''; return; }
  const dir = state.active.dir === 'across' ? 'horizontal' : 'vertical';
  let extra = '';
  if (entry.compound) extra += ' · compuesta';
  tag.textContent = `${entry.number} ${dir}${extra}`;
  text.textContent = entry.clue ? clueText(entry) : '(pista pendiente)';
}

function escapeHtml(s) {
  return s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function clueText(e) {
  let t = e.clue.trim();
  if (e.reversed) t = t.replace(/\s*\([^)]*\)\s*$/, '') + ' (inv)';
  return t;
}

function highlightActiveClueInList() {
  document.querySelectorAll('.clue-item.active').forEach(el => el.classList.remove('active'));
  const entries = state.cellToEntries[`${state.active.row},${state.active.col}`] || {};
  const entry = entries[state.active.dir];
  if (!entry) return;
  const list = state.active.dir === 'across' ? 'acrossList' : 'downList';
  const items = document.getElementById(list).children;
  for (const li of items) {
    if (parseInt(li.dataset.number) === entry.number) {
      li.classList.add('active');
      break;
    }
  }
}

// ---------- TECLADO ----------
function setupKeyboard() {
  document.addEventListener('keydown', (e) => {
    if (state.paused || state.modalOpen) return;
    const r = state.active.row, c = state.active.col;
    if (state.puzzle.grid[r][c] === 1) return;

    if (/^[a-zA-ZñÑ]$/.test(e.key)) {
      writeLetter(r, c, e.key.toUpperCase());
      advanceAfterLetter(r, c);
      return;
    }
    if (e.key === 'Backspace') {
      e.preventDefault();
      if (state.inputs[`${r},${c}`]) {
        writeLetter(r, c, '');
      } else {
        movePrev(r, c);
        const nr = state.active.row, nc = state.active.col;
        writeLetter(nr, nc, '');
      }
      return;
    }
    if (e.key === 'ArrowRight') { e.preventDefault(); moveBy(0, 1); return; }
    if (e.key === 'ArrowLeft')  { e.preventDefault(); moveBy(0, -1); return; }
    if (e.key === 'ArrowDown')  { e.preventDefault(); moveBy(1, 0); return; }
    if (e.key === 'ArrowUp')    { e.preventDefault(); moveBy(-1, 0); return; }
    if (e.key === 'Tab' || (e.key === 'Enter' && !e.target.closest('button'))) {
      e.preventDefault(); moveToNextWord(e.shiftKey); return;
    }
    if (e.key === ' ') {
      e.preventDefault();
      state.active.dir = state.active.dir === 'across' ? 'down' : 'across';
      selectCell(r, c);
    }
  });
}

function writeLetter(r, c, letter) {
  state.inputs[`${r},${c}`] = letter;
  const span = state.cells[r][c].querySelector('.cell-letter');
  if (span) span.textContent = letter;
  state.cells[r][c].classList.remove('wrong', 'right');
  clearCheckMarks(r, c);
  updateClueProgress();
  if (letter) autoSolve();
}

function isComplete() {
  for (let r = 0; r < state.puzzle.size; r++)
    for (let c = 0; c < state.puzzle.size; c++)
      if (state.puzzle.grid[r][c] !== 1 && state.inputs[`${r},${c}`] !== state.puzzle.solution[r][c]) return false;
  return true;
}

function isFull() {
  for (let r = 0; r < state.puzzle.size; r++)
    for (let c = 0; c < state.puzzle.size; c++)
      if (state.puzzle.grid[r][c] !== 1 && !state.inputs[`${r},${c}`]) return false;
  return true;
}

function autoSolve() {
  if (state.solved) return;
  if (isComplete()) return showVictory();
  if (isFull()) showToast('Has rellenado todo, pero algunas palabras no son correctas.');
}

function moveNext(r, c) {
  if (state.active.dir === 'across') {
    let nc = c + 1;
    while (nc < state.puzzle.size && state.puzzle.grid[r][nc] === 1) nc++;
    if (nc < state.puzzle.size) selectCell(r, nc);
  } else {
    let nr = r + 1;
    while (nr < state.puzzle.size && state.puzzle.grid[nr][c] === 1) nr++;
    if (nr < state.puzzle.size) selectCell(nr, c);
  }
}

function movePrev(r, c) {
  if (state.active.dir === 'across') {
    let nc = c - 1;
    while (nc >= 0 && state.puzzle.grid[r][nc] === 1) nc--;
    if (nc >= 0) selectCell(r, nc);
  } else {
    let nr = r - 1;
    while (nr >= 0 && state.puzzle.grid[nr][c] === 1) nr--;
    if (nr >= 0) selectCell(nr, c);
  }
}

function moveBy(dr, dc) {
  const N = state.puzzle.size;
  let r = state.active.row + dr, c = state.active.col + dc;
  while (r >= 0 && r < N && c >= 0 && c < N && state.puzzle.grid[r][c] === 1) {
    r += dr; c += dc;
  }
  if (r >= 0 && r < N && c >= 0 && c < N) {
    if (dr !== 0 && state.active.dir === 'across') state.active.dir = 'down';
    if (dc !== 0 && state.active.dir === 'down') state.active.dir = 'across';
    selectCell(r, c);
  }
}

function advanceAfterLetter(r, c) {
  const entry = (state.cellToEntries[`${r},${c}`] || {})[state.active.dir];
  if (!entry) return moveNext(r, c);
  const cells = entryCells(entry, state.active.dir);
  const last = cells[cells.length - 1];
  if (last[0] === r && last[1] === c) moveToNextWord(false);
  else moveNext(r, c);
}

function moveToNextWord(reverse) {
  const list = state.active.dir === 'across' ? state.puzzle.across : state.puzzle.down;
  const entries = state.cellToEntries[`${state.active.row},${state.active.col}`] || {};
  const current = entries[state.active.dir];
  if (!current) return;
  const idx = list.findIndex(e => e.number === current.number);
  const next = reverse ? (idx - 1 + list.length) % list.length : (idx + 1) % list.length;
  const e = list[next];
  const empty = entryCells(e, state.active.dir).find(([rr, cc]) => !state.inputs[`${rr},${cc}`]);
  const [tr, tc] = empty || [e.row, e.col];
  selectCell(tr, tc, false);
}

// ---------- LISTA DE PISTAS ----------
function buildClueLists() {
  const acrossList = document.getElementById('acrossList');
  const downList = document.getElementById('downList');
  acrossList.innerHTML = '';
  downList.innerHTML = '';

  const render = (entries, list, dir) => {
    for (const e of entries) {
      const li = document.createElement('li');
      li.className = 'clue-item';
      li.dataset.number = e.number;
      let marca = '';
      if (e.compound) marca += ' <span class="clue-tag" title="Compuesta">⊕</span>';
      const pista = e.clue ? escapeHtml(clueText(e)) : '<em style="opacity:.5">(pista pendiente)</em>';
      li.innerHTML = `<span class="clue-num">${e.number}</span><span class="clue-text">${pista}${marca}</span>`;
      li.addEventListener('click', () => {
        state.active.dir = dir;
        selectCell(e.row, e.col, false);
      });
      list.appendChild(li);
    }
  };
  render(state.puzzle.across, acrossList, 'across');
  render(state.puzzle.down, downList, 'down');
}

function clueItem(entry, dir) {
  const list = document.getElementById(dir === 'across' ? 'acrossList' : 'downList');
  return list.querySelector(`.clue-item[data-number="${entry.number}"]`);
}

function entryCells(entry, dir) {
  return Array.from({ length: entry.length }, (_, i) =>
    dir === 'across' ? [entry.row, entry.col + i] : [entry.row + i, entry.col]);
}

function markCheckedClues() {
  const mark = (entry, dir) => {
    const li = clueItem(entry, dir);
    if (!li) return;
    li.classList.remove('ok', 'bad');
    const cells = entryCells(entry, dir);
    if (!cells.every(([r, c]) => state.inputs[`${r},${c}`])) return;
    const right = cells.every(([r, c]) => state.inputs[`${r},${c}`] === state.puzzle.solution[r][c]);
    li.classList.add(right ? 'ok' : 'bad');
  };
  state.puzzle.across.forEach(e => mark(e, 'across'));
  state.puzzle.down.forEach(e => mark(e, 'down'));
}

function clearCheckMarks(r, c) {
  const entries = state.cellToEntries[`${r},${c}`] || {};
  for (const dir of ['across', 'down']) {
    if (entries[dir]) clueItem(entries[dir], dir)?.classList.remove('ok', 'bad');
  }
}

function updateClueProgress() {
  const checkEntry = (entry, dir) => {
    let complete = true;
    for (let i = 0; i < entry.length; i++) {
      const rr = dir === 'across' ? entry.row : entry.row + i;
      const cc = dir === 'across' ? entry.col + i : entry.col;
      if (!state.inputs[`${rr},${cc}`]) { complete = false; break; }
    }
    const list = dir === 'across' ? 'acrossList' : 'downList';
    const items = document.getElementById(list).children;
    for (const li of items) {
      if (parseInt(li.dataset.number) === entry.number) {
        li.classList.toggle('solved', complete);
        break;
      }
    }
  };
  state.puzzle.across.forEach(e => checkEntry(e, 'across'));
  state.puzzle.down.forEach(e => checkEntry(e, 'down'));
}

// ---------- BOTONES ----------
function setupButtons() {
  document.querySelectorAll('.tool-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const action = btn.dataset.action;
      if (action === 'check-menu') toggleMenu('checkMenu');
      else if (action === 'reveal-menu') toggleMenu('revealMenu');
      else if (action === 'clear') clearAll();
      else if (action === 'pause') togglePause();
    });
  });
}

function toggleMenu(id, force) {
  document.querySelectorAll('.tool-menu').forEach(menu => {
    const open = menu.id === id && (force !== undefined ? force : !menu.classList.contains('open'));
    menu.classList.toggle('open', open);
    menu.querySelector('.tool-btn').setAttribute('aria-expanded', open);
  });
}

function setupCheckMenu() {
  const actions = {
    'check-word': checkWord, 'check-all': checkAnswers,
    'reveal-letter': revealLetter, 'reveal-word': revealWord, 'reveal-all': revealAll,
  };
  document.querySelectorAll('.tool-menu-item').forEach(btn => {
    btn.addEventListener('click', () => {
      toggleMenu(null);
      if (state.paused) return;
      actions[btn.dataset.action]();
    });
  });
  document.addEventListener('click', e => {
    if (!e.target.closest('.tool-menu')) toggleMenu(null);
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') toggleMenu(null); });
}

function showToast(msg) {
  let t = document.getElementById('toast');
  if (!t) {
    t = document.createElement('div');
    t.id = 'toast';
    t.className = 'toast';
    document.body.appendChild(t);
  }
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove('show'), 3500);
}

function checkCell(r, c) {
  const got = state.inputs[`${r},${c}`] || '';
  const cell = state.cells[r][c];
  cell.classList.remove('wrong', 'right');
  if (!got) return false;
  const ok = got === state.puzzle.solution[r][c];
  cell.classList.add(ok ? 'right' : 'wrong');
  return ok;
}

function checkWord() {
  if (!state.solved) state.checks++;
  const dir = state.active.dir;
  const entry = (state.cellToEntries[`${state.active.row},${state.active.col}`] || {})[dir];
  if (!entry) return;
  const cells = entryCells(entry, dir);
  const results = cells.map(([r, c]) => checkCell(r, c));
  const li = clueItem(entry, dir);
  if (!li) return;
  li.classList.remove('ok', 'bad');
  if (cells.every(([r, c]) => state.inputs[`${r},${c}`])) li.classList.add(results.every(Boolean) ? 'ok' : 'bad');
}

function checkAnswers() {
  if (!state.solved) state.checks++;
  let allRight = true, hasInput = false;
  for (let r = 0; r < state.puzzle.size; r++) {
    for (let c = 0; c < state.puzzle.size; c++) {
      if (state.puzzle.grid[r][c] === 1) continue;
      const expected = state.puzzle.solution[r][c];
      const got = state.inputs[`${r},${c}`] || '';
      if (got) hasInput = true;
      const cell = state.cells[r][c];
      cell.classList.remove('wrong', 'right');
      if (got && got !== expected) { cell.classList.add('wrong'); allRight = false; }
      else if (got) cell.classList.add('right');
      else allRight = false;
    }
  }
  markCheckedClues();
  if (allRight && hasInput && !state.solved) showVictory();
}

function revealCell(r, c) {
  if (state.puzzle.grid[r][c] === 1) return;
  const expected = state.puzzle.solution[r][c];
  if (!state.solved && state.inputs[`${r},${c}`] !== expected) state.reveals++;
  writeLetter(r, c, expected);
  state.cells[r][c].classList.add('right');
}

function revealLetter() {
  revealCell(state.active.row, state.active.col);
}

function revealWord() {
  const dir = state.active.dir;
  const entry = (state.cellToEntries[`${state.active.row},${state.active.col}`] || {})[dir];
  if (!entry) return;
  entryCells(entry, dir).forEach(([r, c]) => { if (!state.solved) revealCell(r, c); });
}

function revealAll() {
  if (state.solved) return;
  if (!confirm('Si revelas todo el crucigrama, hoy no puntuarás en el ranking. ¿Continuar?')) return;
  state.solved = true;
  state.gaveUp = true;
  for (let r = 0; r < state.puzzle.size; r++)
    for (let c = 0; c < state.puzzle.size; c++) {
      if (state.puzzle.grid[r][c] === 1) continue;
      writeLetter(r, c, state.puzzle.solution[r][c]);
      state.cells[r][c].classList.add('right');
    }
  markCheckedClues();
  if (window.Competition) Competition.giveUp();
  showToast('Crucigrama revelado. Hoy no puntúas en el ranking.');
}

function clearAll() {
  if (!confirm('¿Borrar todo el crucigrama?')) return;
  state.inputs = {};
  for (let r = 0; r < state.puzzle.size; r++) {
    for (let c = 0; c < state.puzzle.size; c++) {
      const cell = state.cells[r][c];
      if (!cell || cell.classList.contains('black')) continue;
      const span = cell.querySelector('.cell-letter');
      if (span) span.textContent = '';
      cell.classList.remove('wrong', 'right');
    }
  }
  document.querySelectorAll('.clue-item').forEach(el => el.classList.remove('solved', 'ok', 'bad'));
}

function togglePause() {
  if (state.solved) return;
  setPaused(!state.paused);
  if (window.Competition) Competition.setPaused(state.paused);
}

function setPaused(paused) {
  state.paused = paused;
  if (!paused) state.startTime = Date.now() - state.elapsed * 1000;
  document.querySelector('.puzzle-grid').classList.toggle('is-paused', paused);
  const btn = document.getElementById('pauseBtn');
  btn.innerHTML = state.paused
    ? '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg> Reanudar'
    : '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg> Pausar';
}

function showVictory() {
  state.solved = true;
  const time = document.getElementById('timer').textContent;
  const overlay = document.createElement('div');
  overlay.className = 'victory-overlay';
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(26,24,20,.85);display:flex;align-items:center;justify-content:center;z-index:1000;backdrop-filter:blur(8px);';
  overlay.innerHTML = `
    <div style="background:var(--paper);padding:48px 56px;border-radius:14px;text-align:center;max-width:420px;">
      <div style="font-family:var(--serif);font-size:48px;font-weight:500;letter-spacing:-0.03em;margin-bottom:8px;">¡Resuelto!</div>
      <div style="font-family:var(--mono);font-size:32px;color:var(--accent);margin-bottom:24px;">${time}</div>
      <div style="color:var(--ink-soft);margin-bottom:16px;">Has completado el crucigrama del día.</div>
      <div class="victory-official" id="victoryOfficial"></div>
      <button class="btn-primary" onclick="this.parentElement.parentElement.remove()" style="font-size:14px;">Cerrar</button>
    </div>`;
  document.body.appendChild(overlay);
  if (window.Competition) Competition.onSolved();
}

// ---------- TEMA + TIMERS ----------
document.getElementById('themeToggle').addEventListener('click', () => {
  const cur = document.documentElement.dataset.theme;
  document.documentElement.dataset.theme = cur === 'dark' ? 'light' : 'dark';
});

function startTimer() {
  setInterval(() => {
    if (state.paused) return;
    if (state.solved) return;
    state.elapsed = Math.floor((Date.now() - state.startTime) / 1000);
    const m = String(Math.floor(state.elapsed / 60)).padStart(2, '0');
    const s = String(state.elapsed % 60).padStart(2, '0');
    document.getElementById('timer').textContent = `${m}:${s}`;
  }, 1000);
}

function startCountdown() {
  const el = document.getElementById('countdown');
  setInterval(() => { el.textContent = nextPuzzleCountdown(); }, 1000);
  el.textContent = nextPuzzleCountdown();
}

function fillHeroStats() {
  document.getElementById('statPlayers').textContent = '—';
  document.getElementById('statAvg').textContent = '—';
  document.getElementById('statBest').textContent = '—';
}

function showPracticeBanner() {
  const bar = document.createElement('div');
  bar.className = 'practice-banner';
  bar.innerHTML = `Modo práctica: crucigrama del ${escapeHtml(formatDate(new Date(state.puzzle.date + 'T12:00:00')))}. No cuenta para el ranking.
    <a href="${location.pathname}">Volver al de hoy</a>`;
  document.querySelector('.puzzle-shell').prepend(bar);
}

function setupHeaderAutoHide() {
  const header = document.querySelector('.site-header');
  if (!header) return;
  let lastY = window.scrollY;
  window.addEventListener('scroll', () => {
    const y = window.scrollY;
    if (y > lastY && y > header.offsetHeight) header.classList.add('header-hidden');
    else if (y < lastY - 4 || y <= header.offsetHeight) header.classList.remove('header-hidden');
    lastY = y;
  }, { passive: true });
}

// ---------- INIT ----------
async function init() {
  document.getElementById('todayDate').textContent = formatDate(new Date());
  document.getElementById('year').textContent = new Date().getFullYear();
  startCountdown();
  fillHeroStats();
  setupHeaderAutoHide();
  const ok = await loadPuzzle();
  if (!ok) return;
  if (state.practice) {
    document.getElementById('todayDate').textContent = formatDate(new Date(state.puzzle.date + 'T12:00:00'));
    showPracticeBanner();
  }
  document.getElementById('editionNumber').textContent =
    String(state.puzzle.edition || 1).padStart(3, '0');
  buildGrid();
  buildClueLists();
  setupKeyboard();
  setupButtons();
  setupCheckMenu();
  startTimer();
  if (window.Ranking) Ranking.setup();
  if (window.Pages) Pages.setup();
  if (window.Competition) Competition.init(state);
}

init();
