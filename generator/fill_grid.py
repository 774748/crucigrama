#!/usr/bin/env python3
"""Template + constraint-satisfaction crossword generator (drop-in replacement for generate_grid.py)."""
import argparse
import json
import random
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
SIZE = 15
MIN_LEN = 3
MIN_FREQ = 0.5
MAX_LEN = 8
REVERSED_PENALTY = 2.5
REVERSED_MAX_RATIO = 0.06
NODE_LIMIT = 20000
TIME_LIMIT = 600


def normalize(w):
    w = w.strip().upper().replace("Ñ", "\0")
    w = "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")
    return w.replace("\0", "Ñ")


def load_freq():
    try:
        from wordfreq import top_n_list, zipf_frequency
    except ImportError:
        return {}
    freq = {}
    for w in top_n_list("es", 300000):
        if w.isalpha():
            k = normalize(w)
            freq[k] = max(freq.get(k, 0.0), zipf_frequency(w, "es"))
    return freq


def load_lexicon(freq):
    base = {normalize(l) for l in (HERE / "whitelist.txt").read_text(encoding="utf-8").splitlines() if l.strip()}
    black = set()
    bl = HERE / "blacklist.txt"
    if bl.exists():
        black = {normalize(l) for l in bl.read_text(encoding="utf-8").splitlines() if l.strip()}
    words = {w: w for w in base}
    for w in base:
        if w[-1] in "AEIOU":
            forms = [w + "S"]
        elif w[-1] not in "SX":
            forms = [w + "ES"]
        else:
            forms = []
        if w.endswith("O"):
            forms += [w[:-1] + "A", w[:-1] + "AS"]
        for f in forms:
            min_freq = 2.0 if f.endswith("S") and not f.endswith("AS") else 3.0
            if f not in base and freq.get(f, 0) >= min_freq:
                words[f] = w
    extra = HERE / "whitelist_extra.txt"
    if extra.exists():
        for l in extra.read_text(encoding="utf-8").splitlines():
            if l.strip():
                words.setdefault(normalize(l), normalize(l))
    return {w: lemma for w, lemma in words.items()
            if w.isalpha() and MIN_LEN <= len(w) <= MAX_LEN and w not in black and lemma not in black
            and (not freq or freq.get(w, 0) >= MIN_FREQ)}


class Lexicon:
    def __init__(self, words, freq, rng, allow_reversed=True):
        self.by_len = {}
        entries = []
        for w in sorted(words):
            score = freq.get(w, 0.0) + rng.random() * 1.5
            entries.append((w, w, False, score))
            if allow_reversed and freq.get(w, 0) >= 3.0:
                r = w[::-1]
                if r != w and r not in words:
                    entries.append((r, w, True, score - REVERSED_PENALTY))
        for ans, orig, rev, score in entries:
            self.by_len.setdefault(len(ans), []).append((score, ans, orig, rev))
        self.masks = {}
        for L, lst in self.by_len.items():
            lst.sort(reverse=True)
            m = [dict() for _ in range(L)]
            for i, (_, ans, _, _) in enumerate(lst):
                bit = 1 << i
                for p, ch in enumerate(ans):
                    m[p][ch] = m[p].get(ch, 0) | bit
            self.masks[L] = m
            self.by_len[L] = lst
        self.full = {L: (1 << len(lst)) - 1 for L, lst in self.by_len.items()}


def runs(grid, n):
    out = []
    for r in range(n):
        c = 0
        while c < n:
            if grid[r][c]:
                c += 1
                continue
            s = c
            while c < n and not grid[r][c]:
                c += 1
            out.append(("A", r, s, c - s))
    for c in range(n):
        r = 0
        while r < n:
            if grid[r][c]:
                r += 1
                continue
            s = r
            while r < n and not grid[r][c]:
                r += 1
            out.append(("D", s, c, r - s))
    return out


def connected(grid, n):
    cells = [(r, c) for r in range(n) for c in range(n) if not grid[r][c]]
    if not cells:
        return False
    seen = {cells[0]}
    stack = [cells[0]]
    while stack:
        r, c = stack.pop()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (r + dr, c + dc)
            if 0 <= q[0] < n and 0 <= q[1] < n and not grid[q[0]][q[1]] and q not in seen:
                seen.add(q)
                stack.append(q)
    return len(seen) == len(cells)


def make_template(n, rng, max_len=MAX_LEN, tries=400):
    for _ in range(tries):
        g = [[0] * n for _ in range(n)]
        ok = True
        for _ in range(500):
            long_runs = [x for x in runs(g, n) if x[3] > max_len]
            if not long_runs:
                break
            d, r, c, L = rng.choice(long_runs)
            options = [k for k in range(L) if (k == 0 or k >= MIN_LEN) and (L - k - 1 == 0 or L - k - 1 >= MIN_LEN)]
            rng.shuffle(options)
            placed = False
            for k in options:
                rr, cc = (r, c + k) if d == "A" else (r + k, c)
                mr, mc = n - 1 - rr, n - 1 - cc
                g2 = [row[:] for row in g]
                g2[rr][cc] = g2[mr][mc] = 1
                if all(x[3] >= MIN_LEN for x in runs(g2, n)):
                    g = g2
                    placed = True
                    break
            if not placed:
                ok = False
                break
        if ok and all(MIN_LEN <= x[3] <= max_len for x in runs(g, n)) and connected(g, n):
            return g
    return None


class Filler:
    def __init__(self, grid, lex, rng):
        self.n = len(grid)
        self.grid = grid
        self.lex = lex
        self.rng = rng
        self.slots = [s for s in runs(grid, self.n) if s[3] >= MIN_LEN]
        self.cells = []
        self.cross = []
        cell_slots = {}
        for i, (d, r, c, L) in enumerate(self.slots):
            cs = [(r, c + k) if d == "A" else (r + k, c) for k in range(L)]
            self.cells.append(cs)
            for p, cell in enumerate(cs):
                cell_slots.setdefault(cell, []).append((i, p))
        for i, cs in enumerate(self.cells):
            x = []
            for p, cell in enumerate(cs):
                for j, q in cell_slots[cell]:
                    if j != i:
                        x.append((p, j, q))
            self.cross.append(x)
        self.letters = {}
        self.assign = [None] * len(self.slots)
        self.used = set()
        self.nodes = 0

    def candidates(self, i):
        L = self.slots[i][3]
        if L not in self.lex.masks:
            return 0
        m = self.lex.full[L]
        masks = self.lex.masks[L]
        for p, cell in enumerate(self.cells[i]):
            ch = self.letters.get(cell)
            if ch:
                m &= masks[p].get(ch, 0)
                if not m:
                    return 0
        return m

    def solve(self, deadline):
        best, best_count, best_mask = None, None, 0
        for i, a in enumerate(self.assign):
            if a is not None:
                continue
            m = self.candidates(i)
            cnt = m.bit_count()
            if cnt == 0:
                return False
            if best is None or cnt < best_count:
                best, best_count, best_mask = i, cnt, m
                if cnt == 1:
                    break
        if best is None:
            return True
        self.nodes += 1
        if self.nodes > NODE_LIMIT or time.time() > deadline:
            return False
        L = self.slots[best][3]
        lst = self.lex.by_len[L]
        m = best_mask
        tried = 0
        while m and tried < 60:
            low = m & -m
            idx = low.bit_length() - 1
            m ^= low
            _, ans, orig, rev = lst[idx]
            if orig in self.used:
                continue
            if rev and self.reversed_count() >= REVERSED_MAX_RATIO * len(self.slots):
                continue
            tried += 1
            placed = []
            for p, cell in enumerate(self.cells[best]):
                if cell not in self.letters:
                    self.letters[cell] = ans[p]
                    placed.append(cell)
            self.assign[best] = (ans, orig, rev)
            self.used.add(orig)
            if self.forward_ok(best) and self.solve(deadline):
                return True
            self.used.discard(orig)
            self.assign[best] = None
            for cell in placed:
                del self.letters[cell]
            if self.nodes > NODE_LIMIT or time.time() > deadline:
                return False
        return False

    def reversed_count(self):
        return sum(1 for a in self.assign if a and a[2])

    def forward_ok(self, i):
        for _, j, _ in self.cross[i]:
            if self.assign[j] is None and not self.candidates(j):
                return False
            if self.assign[j] is None and self.all_letters(j):
                return False
        return True

    def all_letters(self, j):
        if not all(cell in self.letters for cell in self.cells[j]):
            return False
        word = "".join(self.letters[c] for c in self.cells[j])
        lst = self.lex.by_len[len(word)]
        m = self.candidates(j)
        while m:
            low = m & -m
            idx = low.bit_length() - 1
            m ^= low
            if lst[idx][2] not in self.used:
                return False
        return True


def number_entries(grid, slots, assign):
    n = len(grid)
    numbers = {}
    k = 1
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                continue
            a = (c == 0 or grid[r][c - 1]) and c + 1 < n and not grid[r][c + 1]
            d = (r == 0 or grid[r - 1][c]) and r + 1 < n and not grid[r + 1][c]
            if a or d:
                numbers[(r, c)] = k
                k += 1
    across, down = [], []
    for (d, r, c, L), (ans, orig, rev) in zip(slots, assign):
        e = {"row": r, "col": c, "length": L, "answer": ans, "original": orig,
             "reversed": rev, "compound": False, "short": False, "clue": "",
             "number": numbers[(r, c)]}
        (across if d == "A" else down).append(e)
    across.sort(key=lambda e: e["number"])
    down.sort(key=lambda e: e["number"])
    return across, down


def generate(seed, size=SIZE, time_limit=TIME_LIMIT, allow_reversed=True, verbose=True):
    rng = random.Random(seed)
    t0 = time.time()
    freq = load_freq()
    words = load_lexicon(freq)
    if verbose:
        print(f"[lexicon] {len(words)} words (freq data: {'yes' if freq else 'no'})")
    deadline = t0 + time_limit
    attempt = 0
    while time.time() < deadline:
        attempt += 1
        lex = Lexicon(words, freq, rng, allow_reversed)
        grid = make_template(size, rng)
        if grid is None:
            continue
        f = Filler(grid, lex, rng)
        ok = f.solve(min(deadline, time.time() + 90))
        black = sum(map(sum, grid)) / size ** 2
        if verbose:
            print(f"[try {attempt}] black={black:.0%} slots={len(f.slots)} nodes={f.nodes} -> {'OK' if ok else 'fail'}")
        if ok:
            solution = [["" if grid[r][c] else f.letters[(r, c)] for c in range(size)] for r in range(size)]
            across, down = number_entries(grid, f.slots, f.assign)
            return grid, solution, across, down, f
    raise RuntimeError("No grid filled within the time limit")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--seed", default=None)
    ap.add_argument("--size", type=int, default=SIZE)
    ap.add_argument("--out", default=str(HERE.parent / "puzzle.json"))
    ap.add_argument("--time-limit", type=int, default=TIME_LIMIT)
    ap.add_argument("--no-reversed", action="store_true")
    a = ap.parse_args()
    grid, solution, across, down, f = generate(a.seed or a.date, a.size, a.time_limit, not a.no_reversed)
    for row in solution:
        print(" ".join(ch or "█" for ch in row))
    puzzle = {"date": a.date, "edition": 1, "size": a.size, "grid": grid, "solution": solution,
              "across": across, "down": down}
    Path(a.out).write_text(json.dumps(puzzle, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[save] {a.out}: {len(across)} across, {len(down)} down")


if __name__ == "__main__":
    sys.setrecursionlimit(5000)
    main()
