"""
OmniQuery evaluation harness.

Runs every question in eval/dataset.json through the real LangGraph agent
(real Ollama model, real Tavily search) and records, per question:

  * what the router decided (search or not),
  * every search query the model wrote and what Tavily returned,
  * the final answer, latency and token counts,

then grades the answer and attributes each failure to the stage that caused it:

  router_miss       should have searched, router said no          -> LLM
  tool_not_called   router said yes, model answered from memory   -> LLM
  bad_query         model's searches lacked the answer, but searching the
                    question as written finds it                   -> LLM (query writing)
  search_miss       neither the model's searches nor the question
                    as written return the answer                   -> SEARCH
  reading_miss      the search results contained the answer, the
                    model still answered wrong                     -> LLM (reading)
  knowledge_miss    answered from memory and got it wrong          -> LLM
  search_error      the search API call failed                     -> SEARCH (infra)

Usage:
  python eval/run_eval.py                          # default model from .env
  python eval/run_eval.py --model qwen3:8b --reasoning false
  python eval/run_eval.py --search-mode legacy --label baseline
  python eval/run_eval.py --ids w01,w09 -v         # a few questions, verbose
  python eval/run_eval.py --compare eval/results/*.json
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import statistics
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
RESULTS_DIR = EVAL_DIR / "results"
CACHE_DIR = EVAL_DIR / ".cache"

LLM_BUCKETS = {"router_miss", "tool_not_called", "bad_query", "reading_miss", "knowledge_miss"}
SEARCH_BUCKETS = {"search_miss", "search_error"}


# ── Grading ──────────────────────────────────────────────────────────────────

def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def _has(haystack: str, needle: str) -> bool:
    """Whole-word/phrase match, so 'au' doesn't match 'because' and '6' doesn't match '16'."""
    n = re.escape(_norm(needle))
    return re.search(rf"(?<![a-z0-9]){n}(?![a-z0-9])", haystack) is not None


def matches(text: str, groups: list[list[str]]) -> bool:
    hay = _norm(text)
    return all(any(_has(hay, alt) for alt in group) for group in groups)


def grade(answer: str, q: dict) -> bool:
    """Correct = every answer group matches and no `reject` phrase appears."""
    if any(_has(_norm(answer), bad) for bad in q.get("reject", [])):
        return False
    return matches(answer, q["answers"])


# ── Run one question ─────────────────────────────────────────────────────────

def _oracle_search(search_mod, original_search, question: str, mode: str) -> str:
    """Tavily called directly with the question as written, cached on disk."""
    CACHE_DIR.mkdir(exist_ok=True)
    key = hashlib.sha256(f"{mode}|{question}".encode()).hexdigest()[:16]
    path = CACHE_DIR / f"oracle_{key}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    try:
        text, _ = original_search(question)
    except Exception as exc:  # noqa: BLE001
        return f"__ERROR__ {exc}"
    path.write_text(text, encoding="utf-8")
    return text


def run_question(q: dict, ctx: dict, verbose: bool) -> dict:
    from langchain_core.messages import AIMessage, HumanMessage

    rec = {"router": [], "searches": []}
    ctx["current"] = rec

    t0 = time.perf_counter()
    error = None
    try:
        state = ctx["graph"].invoke({"messages": [HumanMessage(content=q["question"])]})
        out = state.get("messages", [])
        answer = out[-1].content if out else ""
    except Exception as exc:  # noqa: BLE001
        out, answer, error = [], "", f"{type(exc).__name__}: {exc}"
    latency = time.perf_counter() - t0

    # Token stats from Ollama's response metadata.
    prompt_tokens, gen_tokens, gen_secs = [], 0, 0.0
    for m in out:
        if isinstance(m, AIMessage):
            md = m.response_metadata or {}
            if md.get("prompt_eval_count"):
                prompt_tokens.append(md["prompt_eval_count"])
            gen_tokens += md.get("eval_count", 0) or 0
            gen_secs += (md.get("eval_duration", 0) or 0) / 1e9

    routed = any(rec["router"]) if rec["router"] else None
    searched = bool(rec["searches"])
    search_text = "\n".join(s["result"] for s in rec["searches"] if s.get("result"))
    search_errors = [s["error"] for s in rec["searches"] if s.get("error")]

    correct = error is None and grade(answer, q)
    retrieval_ok = matches(search_text, q["answers"]) if searched else None

    oracle_ok = None
    bucket = None
    if not correct:
        if error:
            bucket = "agent_error"
        elif not searched:
            if q["kind"] == "web":
                bucket = "router_miss" if routed is False else "tool_not_called"
            else:
                bucket = "knowledge_miss"
        elif search_errors and not search_text:
            bucket = "search_error"
        elif retrieval_ok:
            bucket = "reading_miss"
        else:
            oracle = _oracle_search(ctx["search_mod"], ctx["original_search"], q["question"], ctx["search_mode"])
            oracle_ok = (not oracle.startswith("__ERROR__")) and matches(oracle, q["answers"])
            bucket = "bad_query" if oracle_ok else "search_miss"

    result = {
        "id": q["id"],
        "kind": q["kind"],
        "domain": q["domain"],
        "difficulty": q.get("difficulty", "easy"),
        "question": q["question"],
        "expect_search": q["kind"] == "web",
        "routed_to_search": routed,
        "searched": searched,
        "search_queries": [s["query"] for s in rec["searches"]],
        "retrieval_ok": retrieval_ok,
        "oracle_ok": oracle_ok,
        "answer": answer,
        "correct": correct,
        "bucket": bucket,
        "error": error,
        "latency_s": round(latency, 2),
        "max_prompt_tokens": max(prompt_tokens) if prompt_tokens else None,
        "gen_tokens": gen_tokens,
        "gen_tok_per_s": round(gen_tokens / gen_secs, 1) if gen_secs else None,
        "search_results": [s.get("result") or s.get("error") for s in rec["searches"]],
    }

    mark = "PASS" if correct else f"FAIL[{bucket}]"
    print(f"  {q['id']:4} {mark:22} {latency:6.1f}s  route={routed!s:5}  "
          f"queries={result['search_queries']}")
    if verbose or not correct:
        print(f"       Q: {q['question']}")
        print(f"       A: {answer[:300]!r}")
    return result


# ── Summaries ────────────────────────────────────────────────────────────────

def summarize(results: list[dict], meta: dict) -> dict:
    def acc(rows):
        return round(100 * sum(r["correct"] for r in rows) / len(rows), 1) if rows else None

    groups = {
        "overall": results,
        "memory": [r for r in results if r["kind"] == "memory"],
        "web": [r for r in results if r["kind"] == "web"],
        "web_sports": [r for r in results if r["kind"] == "web" and r["domain"] == "sports"],
        "memory_sports": [r for r in results if r["kind"] == "memory" and r["domain"] == "sports"],
        "web_easy": [r for r in results if r["kind"] == "web" and r["difficulty"] == "easy"],
        "web_hard": [r for r in results if r["kind"] == "web" and r["difficulty"] == "hard"],
    }
    buckets: dict[str, int] = {}
    for r in results:
        if r["bucket"]:
            buckets[r["bucket"]] = buckets.get(r["bucket"], 0) + 1

    routed = [r for r in results if r["routed_to_search"] is not None]
    router_acc = (
        round(100 * sum(r["routed_to_search"] == r["expect_search"] for r in routed) / len(routed), 1)
        if routed else None
    )
    lat = sorted(r["latency_s"] for r in results)
    tps = [r["gen_tok_per_s"] for r in results if r["gen_tok_per_s"]]
    ctx_limit = meta.get("num_ctx") or 4096
    truncated = sum(1 for r in results if (r["max_prompt_tokens"] or 0) >= ctx_limit - 8)

    return {
        "accuracy": {k: acc(v) for k, v in groups.items()},
        "counts": {k: len(v) for k, v in groups.items()},
        "router_accuracy": router_acc,
        "failures": buckets,
        "failures_llm": sum(v for k, v in buckets.items() if k in LLM_BUCKETS),
        "failures_search": sum(v for k, v in buckets.items() if k in SEARCH_BUCKETS),
        "latency_p50_s": statistics.median(lat) if lat else None,
        "latency_p95_s": lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))] if lat else None,
        "gen_tok_per_s_median": statistics.median(tps) if tps else None,
        "prompts_hitting_ctx_limit": truncated,
    }


def print_summary(summary: dict, meta: dict) -> None:
    a = summary["accuracy"]
    c = summary["counts"]
    print("\n" + "=" * 72)
    print(f"{meta['label']}  |  model={meta['model']}  search_mode={meta['search_mode']}")
    print("-" * 72)
    for k in ("overall", "memory", "web", "web_easy", "web_hard", "web_sports", "memory_sports"):
        print(f"  {k:14} {a[k]!s:>5}%   (n={c[k]})")
    print(f"  router accuracy        {summary['router_accuracy']}%")
    print(f"  failures               {summary['failures']}")
    print(f"     blamed on LLM: {summary['failures_llm']}   blamed on search: {summary['failures_search']}")
    print(f"  latency p50/p95        {summary['latency_p50_s']}s / {summary['latency_p95_s']}s")
    print(f"  generation speed       {summary['gen_tok_per_s_median']} tok/s (median)")
    print(f"  prompts at ctx limit   {summary['prompts_hitting_ctx_limit']}")
    print("=" * 72)


def regrade(paths: list[str]) -> None:
    """Re-score saved answers against the current dataset keys (no model calls)."""
    keys = {q["id"]: q for q in json.loads((EVAL_DIR / "dataset.json").read_text(encoding="utf-8"))["questions"]}
    for p in paths:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        changed = []
        for r in data["results"]:
            q = keys.get(r["id"])
            if not q:
                continue
            r.setdefault("difficulty", q.get("difficulty", "easy"))
            ok = r["error"] is None and grade(r["answer"], q)
            if ok != r["correct"]:
                changed.append(f"{r['id']}:{'PASS' if ok else 'FAIL'}")
                r["correct"] = ok
                r["bucket"] = None if ok else "regraded_fail"
        data["summary"] = summarize(data["results"], data["meta"])
        Path(p).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{p}: {', '.join(changed) or 'no change'}")


def compare(paths: list[str]) -> None:
    rows = []
    for p in paths:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        m, s = data["meta"], data["summary"]
        rows.append((m["label"], m["model"], m["search_mode"], s, m))
    hdr = ("run", "model", "search", "overall", "memory", "web easy", "web hard",
           "router", "LLM fails", "search fails", "p50 s", "tok/s", "on GPU")
    print("| " + " | ".join(hdr) + " |")
    print("|" + "---|" * len(hdr))
    for label, model, mode, s, m in rows:
        a = s["accuracy"]
        print(f"| {label} | {model} | {mode} | {a['overall']}% | {a['memory']}% | {a.get('web_easy')}% | "
              f"{a.get('web_hard')}% | {s['router_accuracy']}% | {s['failures_llm']} | "
              f"{s['failures_search']} | {s['latency_p50_s']} | {s['gen_tok_per_s_median']} | "
              f"{int(100 * m['gpu_fraction']) if m.get('gpu_fraction') is not None else '?'}% |")


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="Ollama model (default: OLLAMA_MODEL from .env)")
    ap.add_argument("--num-ctx", type=int, help="Context window to request from Ollama")
    ap.add_argument("--reasoning", choices=["true", "false"], help="Thinking mode for qwen3-style models")
    ap.add_argument("--search-mode", help="Search strategy (see app/tools/search.py)")
    ap.add_argument("--ids", help="Comma-separated question ids to run")
    ap.add_argument("--kind", choices=["memory", "web"], help="Only run one kind of question")
    ap.add_argument("--difficulty", choices=["easy", "hard"], help="Only run one difficulty")
    ap.add_argument("--label", help="Name for this run (default: model + search mode)")
    ap.add_argument("-v", "--verbose", action="store_true", help="Print every answer")
    ap.add_argument("--compare", nargs="+", help="Print a comparison table of saved result files")
    ap.add_argument("--regrade", nargs="+", help="Re-score saved result files with the current answer keys")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.regrade:
        regrade([p for pat in args.regrade for p in sorted(glob.glob(pat))])
        return

    if args.compare:
        paths = [p for pat in args.compare for p in sorted(glob.glob(pat))]
        compare(paths)
        return

    # Configure the app through env vars BEFORE importing it.
    if args.model:
        os.environ["OLLAMA_MODEL"] = args.model
    if args.num_ctx:
        os.environ["OLLAMA_NUM_CTX"] = str(args.num_ctx)
    if args.reasoning:
        os.environ["OLLAMA_REASONING"] = args.reasoning
    if args.search_mode:
        os.environ["SEARCH_MODE"] = args.search_mode
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    sys.path.insert(0, str(ROOT))

    import logging
    logging.getLogger("web_search_agent").setLevel(logging.WARNING)

    from app import config, nodes
    from app.graph import agent_graph
    from app.tools import search as search_mod

    if not config.TAVILY_API_KEY:
        sys.exit("TAVILY_API_KEY is not set; web questions cannot be evaluated.")

    ctx: dict = {
        "graph": agent_graph,
        "search_mod": search_mod,
        "search_mode": getattr(search_mod, "SEARCH_MODE", "default"),
    }

    # Hook the router and the search call. Both are looked up as module
    # globals at call time, so replacing them here instruments the real agent.
    original_router = nodes.needs_search
    original_search = search_mod._search_tavily
    ctx["original_search"] = original_search

    def traced_router(query: str) -> bool:
        decision = original_router(query)
        ctx["current"]["router"].append(decision)
        return decision

    def traced_search(query: str) -> tuple[str, list[dict]]:
        entry = {"query": query}
        ctx["current"]["searches"].append(entry)
        try:
            result = original_search(query)
            entry["result"] = result[0]
            return result
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
            raise

    nodes.needs_search = traced_router
    search_mod._search_tavily = traced_search

    dataset = json.loads((EVAL_DIR / "dataset.json").read_text(encoding="utf-8"))
    questions = dataset["questions"]
    if args.ids:
        wanted = set(args.ids.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    if args.kind:
        questions = [q for q in questions if q["kind"] == args.kind]
    if args.difficulty:
        questions = [q for q in questions if q.get("difficulty", "easy") == args.difficulty]

    meta = {
        "label": args.label or f"{config.OLLAMA_MODEL}__{ctx['search_mode']}",
        "model": config.OLLAMA_MODEL,
        "num_ctx": config.OLLAMA_NUM_CTX or None,
        "reasoning": config.OLLAMA_REASONING or None,
        "search_mode": ctx["search_mode"],
        "dataset_as_of": dataset["as_of"],
        "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "n_questions": len(questions),
    }
    print(f"Running {len(questions)} questions | {meta['label']}")

    # Warm-up so model load time doesn't land on the first question.
    try:
        nodes.chat_llm.invoke("hi")
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"Cannot reach Ollama model {config.OLLAMA_MODEL}: {exc}")

    # Record how the model is split between GPU and CPU (from Ollama /api/ps).
    try:
        import httpx
        for m in httpx.get(f"{config.OLLAMA_BASE_URL}/api/ps", timeout=5).json().get("models", []):
            if m.get("name") == config.OLLAMA_MODEL or m.get("model") == config.OLLAMA_MODEL:
                size, vram = m.get("size", 0), m.get("size_vram", 0)
                meta["loaded_size_gb"] = round(size / 1e9, 2)
                meta["gpu_fraction"] = round(vram / size, 2) if size else None
                print(f"Loaded {meta['loaded_size_gb']} GB, {int(100 * (meta['gpu_fraction'] or 0))}% on GPU")
    except Exception as exc:  # noqa: BLE001
        print(f"(could not read Ollama /api/ps: {exc})")

    results = [run_question(q, ctx, args.verbose) for q in questions]
    summary = summarize(results, meta)
    print_summary(summary, meta)

    RESULTS_DIR.mkdir(exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", meta["label"])
    out = RESULTS_DIR / f"{safe}.json"
    out.write_text(json.dumps({"meta": meta, "summary": summary, "results": results},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
