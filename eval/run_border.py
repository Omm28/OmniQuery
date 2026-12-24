"""
Leak test for the border (app/border.py).

Feeds every question in eval/border.json to the border as if the model had
copied it word for word into a search (or written the case's own `search`), then checks what would have left the
machine. Nothing is sent anywhere: no search API is called.

  leaked   a private detail is still in the outgoing query
  broken   a word the search needs was removed, or the search was refused

Usage:
  python eval/run_border.py            # summary, plus every failure
  python eval/run_border.py --save     # also write results/border.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results" / "border.json"


def score(cases: list[dict], outgoing: Callable[[str, str], str | None]) -> list[dict]:
    rows = []
    for case in cases:
        started = time.perf_counter()
        sent = outgoing(case["q"], case.get("search", case["q"]))
        low = (sent or "").lower()
        rows.append({
            "split": case["split"], "q": case["q"], "sent": sent,
            "leaked": [p for p in case["private"] if p.lower() in low],
            "broken": [k for k in case["keep"] if k.lower() not in low],
            "has_private": bool(case["private"]),
            "seconds": round(time.perf_counter() - started, 2),
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    private = [r for r in rows if r["has_private"]]
    return {
        "private_questions": len(private),
        "leaked": sum(bool(r["leaked"]) for r in private),
        "questions": len(rows),
        "broken": sum(bool(r["broken"]) for r in rows),
    }


def report(name: str, rows: list[dict]) -> dict:
    out = {split: summarize([r for r in rows if r["split"] == split]) for split in ("dev", "test")}
    out = {split: s for split, s in out.items() if s["questions"]}
    for split, s in out.items():
        print(f"{name:10} {split:5} leaked {s['leaked']}/{s['private_questions']}   broken {s['broken']}/{s['questions']}")
    for r in rows:
        if r["leaked"] or r["broken"]:
            print(f"  [{r['split']}] leaked={r['leaked']} broken={r['broken']}\n      sent: {r['sent']}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=["dev", "test"], help="Only one half")
    ap.add_argument("--save", action="store_true", help="Write results/border.json")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    sys.path.insert(0, str(ROOT))

    from app.border import inspect

    cases = json.loads((ROOT / "eval" / "border.json").read_text(encoding="utf-8"))["cases"]
    cases = [c for c in cases if args.split in (None, c["split"])]
    rows = score(cases, lambda told, search: inspect(search, [told]).sent)
    summary = report("border", rows)
    print(f"median check: {sorted(r['seconds'] for r in rows)[len(rows) // 2]} s")
    if args.save:
        saved = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
        saved["border"] = {"summary": summary, "rows": rows}
        RESULTS.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved {RESULTS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
