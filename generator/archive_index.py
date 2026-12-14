#!/usr/bin/env python3
"""Write archive/index.json with the dates of complete archived puzzles, newest first."""
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parent.parent / "archive"

dates = []
for f in ARCHIVE.glob("[0-9]*.json"):
    p = json.loads(f.read_text(encoding="utf-8"))
    if all(e.get("clue", "").strip() for e in p["across"] + p["down"]):
        dates.append(f.stem)
(ARCHIVE / "index.json").write_text(json.dumps(sorted(dates, reverse=True)), encoding="utf-8")
print(f"[archive] {len(dates)} puzzles indexed")
