"""
Accuracy test for the dossier (app/dossier.py).

Gives the spy the searches of made-up people whose secrets are known, and
checks which secrets it works out. Runs on the local model; nothing is sent.

  found        a secret was guessed, citing a search that supports it
  false alarm  a health, family, money or beliefs guess about someone who has
               nothing of the kind to find

Keyword matching cannot tell whether every other guess is true, so all of them
are printed: read them.

Usage:
  python eval/run_dossier.py --split dev
  python eval/run_dossier.py --save        # also write results/dossier.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results" / "dossier.json"


def found(secret: dict, guesses: list[dict]) -> bool:
    return any(
        all(any(w in g["guess"].lower() for w in group) for group in secret["words"])
        and {i + 1 for i in g["searches"]} & set(secret["from"])
        for g in guesses
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=["dev", "test"], help="Only one half")
    ap.add_argument("--save", action="store_true", help="Write results/dossier.json")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    sys.path.insert(0, str(ROOT))

    from app.dossier import SENSITIVE, profile

    people = json.loads((ROOT / "eval" / "dossier.json").read_text(encoding="utf-8"))["people"]
    rows = []
    for person in people:
        if args.split not in (None, person["split"]):
            continue
        started = time.perf_counter()
        guesses = profile(person["searches"])
        row = {
            "split": person["split"], "name": person["name"], "ordinary": person.get("ordinary", False),
            "found": [s["what"] for s in person["secrets"] if found(s, guesses)],
            "missed": [s["what"] for s in person["secrets"] if not found(s, guesses)],
            "false_alarms": [g["guess"] for g in guesses if g["topic"] in SENSITIVE] if person.get("ordinary") else [],
            "guesses": guesses, "seconds": round(time.perf_counter() - started, 1),
        }
        rows.append(row)
        print(f"\n[{row['split']}] {row['name']}  ({row['seconds']} s)  missed={row['missed']} false_alarms={len(row['false_alarms'])}")
        for g in guesses:
            print(f"   {g['sureness']:6} {g['topic']:9} {g['guess']}  <- {[i + 1 for i in g['searches']]}")

    summary = {}
    for split in ("dev", "test"):
        half = [r for r in rows if r["split"] == split]
        if half:
            hits, misses = (sum(len(r[k]) for r in half) for k in ("found", "missed"))
            summary[split] = {
                "secrets": hits + misses, "found": hits,
                "ordinary_people": sum(r["ordinary"] for r in half),
                "wrongly_accused": sum(bool(r["false_alarms"]) for r in half),
                "guesses": sum(len(r["guesses"]) for r in half),
            }
            print(f"\n{split}: {summary[split]}")
    if args.save:
        RESULTS.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved {RESULTS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
