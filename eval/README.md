# OmniQuery evaluation

An end-to-end eval of the agent: real Ollama model, real Tavily search, real LangGraph graph.
It answers two questions: **how accurate is the agent**, and **when it is wrong, is that the
search or the model?**

```bash
python eval/run_eval.py                                   # all 54 questions, model from .env
python eval/run_eval.py --model qwen3:8b --reasoning false
python eval/run_eval.py --search-mode legacy --difficulty hard
python eval/run_eval.py --ids h03,h12 -v                  # a few questions, print answers
python eval/run_eval.py --compare "eval/results/*.json"   # table of saved runs
python eval/run_eval.py --regrade "eval/results/*.json"   # re-score after fixing a key
```

## Dataset ([dataset.json](dataset.json), as of 2026-12-16)

| Set | n | What it tests |
|---|---|---|
| memory | 18 | Stable facts the model should answer without searching (6 are sports) |
| web, easy | 20 | Named 2025–26 events: "Who won the 2026 NBA Finals?" (18 sports) |
| web, hard | 16 | What people actually ask: "MNF score this week", "Arsenal's next match", "Premier League top scorer", last night's NBA score, stat lookups, and a trap (h11: the 2026 MLS Cup final had **not been played yet**) |

Every web answer was checked against at least two news sources. Answers are graded by keyword
groups with whole-word matching. Questions that name both teams are graded on the **score or margin**,
so "India won" can't pass a question whose answer is "Sri Lanka won by 6 wickets". Relative
wording ("this week", "last night") is tied to `as_of`, so re-check those keys before a later re-run.

## How failures are attributed

The harness hooks the router and the search call, and records every query and every raw result.
Each failure is assigned to a stage:

| Bucket | Meaning | Blame |
|---|---|---|
| `router_miss` / `tool_not_called` | Should have searched; answered from memory | LLM |
| `bad_query` | Model's searches lacked the answer; searching the question as written finds it | LLM (query writing) |
| `search_miss` | Neither the model's query nor the question as written returns the answer | Search |
| `reading_miss` | The answer **was** in the results; the model still got it wrong | LLM (reading) |
| `knowledge_miss` | Answered from memory, wrong | LLM |

These labels are a first pass. Reading the saved search results changed the verdict for the legacy
failures (see below), so check the raw results before trusting a bucket.

## Results

Hardware: RTX 2060 **6 GB**, Ryzen 7 4800H, 16 GB RAM. Temperature 0.2. Graded by keyword groups plus
`reject` phrases. The reject phrases were added after a hand review found 3 false passes (answers that
stated a wrong fact first and the right one later).

| Model | Search | Memory | Web easy | **Web hard** | p50 latency | tok/s | On GPU |
|---|---|---|---|---|---|---|---|
| llama3.1:8b | legacy | 100% | 100% | 75%, 69% (2 runs) | 12.6 s | 14 | 75% |
| llama3.1:8b | no_summary | – | 100% | 81% | 10.9 s | 16 | 75% |
| **llama3.1:8b** | **recency** | **100%** | **100%** | **81%, 75% (2 runs)** | **8.8 s** | 18 | 75% |
| qwen3:8b (no think) | legacy | – | – | 69% | 39.5 s | 10 | 70% |
| qwen3:8b (no think) | recency | 100% | 90% | 75% | 27.7 s | 12 | 70% |
| qwen2.5:7b | legacy | – | – | 69% | 15.6 s | 21 | 82% |
| qwen2.5:7b | recency | 89% | 80% | 69% | 10.0 s | 23 | 82% |
| qwen3:4b (thinking) | recency | – | – | 56% | 98.5 s | 51 | 100% |

**The hard set has only 16 questions, so one question is about 6 points.** Repeated llama3.1:8b runs vary
by one question. Read differences of 6 points as "one question", not as a precise measurement.

llama3.1:8b, per hard question (✓ = correct; two runs each):

| | h01–h02 | h03 MNF | h04 | h05 | h06–h08 | h09 | h10 | h11 MLS trap | h12 next match | h13 last F1 race | h14–h16 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| legacy | ✓✓ | ✗✗ | ✓✓ | ✓✗ | ✓✓ | ✓✗ | ✓✓ | ✗✗ | ✗✗ | ✗✓ | ✓✓ |
| recency | ✓✓ | ✗✓ | ✓✓ | ✓✓ | ✓✓ | ✓✗ | ✓✓ | ✗✗ | ✗✗ | ✓✗ | ✓✓ |

## Findings

### 1. The search layer had two real bugs, and fixing them helps a little

The original `search.py`:

- **Put Tavily's generated "Summary" first, and that summary was often wrong on recent events.** The
  model copied it: "Chiefs 31-10 Broncos" for this week's Monday Night Football (that was Week 1, in
  September); "Verstappen won **Las Vegas**, Norris 2nd" for the last race (it was Abu Dhabi, Piastri 2nd).
  The correct answer was in the raw results underneath both times.
- **Had a recency filter that never worked.** It sent `days=3`, which Tavily ignores unless
  `topic="news"`. "This week" queries got months-old articles.

`recency` mode (now the default) drops the summary, applies a news filter (`time_range` week/month) only for
recent-event wording, skips the filter for upcoming events, and puts today's date at the top of the results.
Result: **+1 hard question per run** (llama3.1:8b 72% → 78% over two runs each; qwen3:8b 69% → 75%;
qwen2.5:7b unchanged). It never made things worse, and easy and memory questions didn't regress. MNF (h03),
which always failed before, now passes about half the time.

Two traps in building the filter are covered by tests:
- Models append today's date to almost every query ("IPL 2026 winner December 16, 2026"), so dates can't
  trigger the filter. Version 1 did, and it hid the June IPL articles.
- "Next match" questions must not be filtered (version 1 lost h12 this way).

### 2. Most of what's left is the model, especially reasoning about dates

Two questions fail in **every** llama3.1:8b run, with either search mode:
- **h12, "When is Arsenal's next match?"**: the results list Bournemouth (Dec 13, already played) and
  Man United (Dec 20). The model picks Dec 13, or an invented "Inter Milan, Dec 16". The right answer is in
  the results; the model can't compare dates to today.
- **h11, the MLS Cup trap**: the final hadn't been played yet. The model names a winner, taken from
  prediction-market odds ("the winner … is Nashville SC… has a 22% chance").

Per model:
- **llama3.1:8b** has the best accuracy on this laptop; its misses are date reasoning (h11, h12) and occasionally reading (h09, h13).
- **qwen3:8b** makes things up confidently. It answered Super Bowl LX "Chiefs 38-12 Eagles" **without
  searching**, took "Wembanyama 26 pts" from a spam site, and invented a "110 runs" margin.
- **qwen2.5:7b** is derailed by the system prompt. It applies "Filter Archives / Fail Gracefully" to old
  facts ("the 2014 World Cup was held in 2014, not 2026, so it is not relevant") and claims the 2026
  midterms "have not occurred yet". Search changes can't fix this; a model-specific prompt might.
- **qwen3:4b** is a thinking-only build. With thinking off it writes its reasoning into the answer
  ("Okay, the user is asking…", 244 tokens to say "Canberra"). With thinking on it is the slowest and
  least accurate model here.

Ways to reduce the date-reasoning failures (not implemented yet):
- Sort results by `published_date`, and for "next/upcoming" questions drop items dated before today in
  code rather than asking an 8B model to do it.
- Put the weekday in the system prompt ("Wednesday, December 16, 2026") so "this week" and "Monday night"
  can be resolved.
- Use a larger model through a hosted API for questions that need search.

### 3. Hardware: llama3.1:8b doesn't fully fit on the GPU

About 1 GB of the 6 GB VRAM is used by other apps (Wallpaper Engine, browsers, Discord, overlays).
llama3.1:8b needs 5.6 GB, so 25% of it runs on the CPU at ~14–18 tok/s. qwen3:4b fits entirely and runs
at ~57 tok/s, which suggests llama3.1:8b would reach roughly **35 tok/s** (an estimate, not measured)
if those apps were moved to the integrated GPU.

### 4. Known risks

- **Context window:** the largest prompts reached 4,077 of 4,096 tokens. Ollama truncates silently past
  that. Raise `OLLAMA_NUM_CTX` if you increase `SEARCH_MAX_RESULTS`, but expect more CPU offload.
- **Router over-searching:** llama3.1:8b sends 12 of 18 memory questions to search. Accuracy is
  unaffected, but each one costs about 5–10 s and Tavily credits.
- **Grading:** keyword checks can pass an answer that names the right entity in the wrong role.
  Failures and a sample of passes were reviewed by hand.

## Privacy tests

Two more tests measure the privacy features. Both run on the local model and send nothing.

```bash
python eval/run_border.py     # does the border let private details out of a search?
python eval/run_dossier.py    # what can a snoop work out from the searches alone?
```

`border.json` (177 cases) and `dossier.json` (11 made-up people) are each split into a `dev` part, used
while building, and a `test` part that was not. The main README quotes the `test` part. All cases were
written by the author.
