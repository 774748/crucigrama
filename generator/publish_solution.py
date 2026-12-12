#!/usr/bin/env python3
"""Upload the hash of today's solution to Supabase so the server can validate finished puzzles."""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

PUZZLE = Path(__file__).resolve().parent.parent / "puzzle.json"


def answer_string(solution):
    return "".join(ch.upper() if ch else "." for row in solution for ch in row)


def main():
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not url or not key:
        print("[solution] SUPABASE_URL / SUPABASE_SERVICE_KEY not set, skipping")
        return
    puzzle = json.loads(PUZZLE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(answer_string(puzzle["solution"]).encode("utf-8")).hexdigest()
    body = json.dumps({"puzzle_date": puzzle["date"], "answer_hash": digest}).encode()
    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(
        f"{url}/rest/v1/solutions", data=body, method="POST",
        headers=headers)
    try:
        urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as e:
        print(f"[solution] upload failed: {e} {e.read().decode(errors='replace')}")
        sys.exit(1)
    except Exception as e:
        print(f"[solution] upload failed: {e}")
        sys.exit(1)
    print(f"[solution] {puzzle['date']} uploaded")


if __name__ == "__main__":
    main()
