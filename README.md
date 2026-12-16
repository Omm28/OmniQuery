# OmniQuery

A research assistant that runs on a local model. Your questions stay on your machine. The only thing that ever leaves is a web search query, and the app shows you every one.

![A conversation in OmniQuery: the question, the masked version the model read, an answer with its sources, and a red EXIT stamp showing the search query that left the laptop](./assets/conversation.png)

## Privacy first

Most "chat with search" apps send everything you type to someone else's servers. OmniQuery works the other way round. The model runs on your own GPU through [Ollama](https://ollama.com/), so a question only leaves your machine when the model decides it needs the web, and even then it doesn't go out as you typed it.

![Animation: a question is typed on the laptop, the name in it is masked as PERSON_1, the local model decides to search, only the search query crosses to the web and gets an EXIT stamp, sources come back, and the answer appears with a record of what left](./assets/workflow.svg)

### What stays and what leaves

| | Where it goes |
|---|---|
| Your question, as typed | Nowhere. It stays on this machine. |
| The question the model reads | The local model only, with personal details replaced by placeholders |
| A web search query | [Tavily](https://tavily.com/), written by the model from the masked question |
| Conversation history | A SQLite file on this machine |
| Your GitHub identity | Used for sign-in only, so each person sees only their own conversations |

### Personal details are masked before the model reads them

Before the model sees your question, [Microsoft Presidio](https://microsoft.github.io/presidio/) finds names, email addresses, phone numbers, locations, card numbers and other personal details. It replaces each one with a placeholder:

```
You type:        I'm Priya Shah. Who won the most recent F1 race?
The model reads: I'm <PERSON_1>. Who won the most recent F1 race?
Search sent:     F1 recent race winner December 16, 2026
```

The model works only with the placeholders, so any search query it writes can only contain placeholders too. When the answer comes back, the placeholders are swapped back for the real values on your machine. Earlier turns of the conversation are masked the same way, so the same person gets the same placeholder throughout.

The interface shows this under your question, as **The model read**, with each masked detail in red.

### Every search is stamped

When an answer used the web, it carries a red **EXIT** stamp with the exact query that left the laptop, plus the date and time. Underneath are the pages the model read, as links. An answer the model gave from its own knowledge gets no stamp, and its passport-style code line ends in `NOTHING<LEFT<THIS<LAPTOP`.

The stamp is built from what the agent actually sent, not from a description of it. You never have to trust a claim that nothing left; you can see what did.

### Limits worth knowing

- **Masking can remove what a search needs.** "What's the weather in Pune?" masks Pune as `<LOCATION_1>`, so the search goes out as `weather in <LOCATION_1> today` and finds nothing. That's the right call for privacy, but the answer suffers.
- **History is stored unmasked**, in a local SQLite file, so you can read your own conversations back. It never leaves the machine, but anyone with access to the machine can read it.
- **Presidio is a statistical model.** It catches most names and contact details, not all of them. Unusual names or details written in an unusual way can slip through.
- **Sign-in uses GitHub.** Signing in tells GitHub you used the app; your questions are never sent there.

## Screens

| New question | Sign in |
|---|---|
| ![The empty page: three steps explaining masking, answering and stamping, a dashed "No exits yet" stamp space, and example questions](./assets/new-question.png) | ![The sign-in page, styled as a passport data page listing the model, the search provider, the privacy approach and what leaves the machine](./assets/sign-in.png) |

<img src="./assets/mobile.png" alt="The same conversation on a phone" width="300" align="right" />

The design borrows from a passport, because that's what a privacy boundary is: the conversation stays on the inside pages, and anything that crosses the border gets stamped. A navy cover holds your history, the pages are security paper, and red ink appears only for what left the machine and for masked details. Each answer ends in a machine-readable line like the bottom of a passport page, recording what happened: `WEB<<1<SEARCH<<16DEC2026<<MASKED<1`.

The design system is written up in [DESIGN.md](DESIGN.md). The interface is plain HTML, CSS and JavaScript, with no build step, self-hosted fonts and no third-party scripts.

<br clear="right" />

## How it works

```mermaid
flowchart LR
    Q[Your question] --> A[Sign-in check]
    A --> F[Word filter]
    F --> M[Presidio masks<br/>personal details]
    M --> R{Local model:<br/>needs the web?}
    R -- no --> L[Answer from<br/>the model]
    R -- yes --> S[Tavily search<br/>masked query]
    S --> L2[Model reads results<br/>up to 3 searches]
    L --> U[Placeholders swapped<br/>back on your machine]
    L2 --> U
    U --> D[(SQLite)]
    U --> V[Answer, sources<br/>and EXIT stamp]
```

The animation above is generated by `scripts/make_workflow_svg.py` (plain SVG, no dependencies).

The agent is a [LangGraph](https://langchain-ai.github.io/langgraph/) ReAct loop. A short routing prompt asks the model whether the question needs current information. If it does, the model gets a `web_search` tool and may call it up to three times before it must answer. Questions about recent events ("today", "this week", "latest") are searched in recent news only; others search the whole web. When you change subject, a topic-shift check tells the model to set the earlier turns aside, so details from one question don't bleed into the next.

## How accurate is it

`eval/` holds an end-to-end evaluation: 54 questions run against the real model and real search. There are 18 general-knowledge questions, 20 about named 2025–26 events, and 16 hard ones that match what people actually ask ("Monday Night Football score this week", "Arsenal's next match"). Every failure is traced to a stage: the routing decision, the query the model wrote, the search results, or the model's reading of them.

With `llama3.1:8b` on an RTX 2060 (6 GB):

| Questions | Correct |
|---|---|
| General knowledge | 100% |
| Named recent events | 100% |
| Hard, recent sports and live results | 75–81% |

The median answer takes 8.8 seconds. The full method, the comparison with three Qwen models, and the search fixes the eval led to are in [eval/README.md](eval/README.md).

## Running it

You need Python 3.10+, [Ollama](https://ollama.com/), a [Tavily](https://tavily.com/) API key (the free tier is enough) and a GitHub OAuth app. An 8B model runs best on a GPU with 6 GB or more (the eval ran on an RTX 2060). Older GPUs and CPU-only machines work too, just more slowly.

```bash
git clone https://github.com/Omm28/OmniQuery.git
cd OmniQuery
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_lg
ollama pull llama3.1:8b
cp .env.example .env
```

Fill in `.env`:

- `TAVILY_API_KEY`: from your Tavily dashboard.
- `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`: create an OAuth app at [github.com/settings/developers](https://github.com/settings/developers) with the callback URL `http://localhost:8000/auth/callback`.
- `JWT_SECRET_KEY`: any long random string, for example from `python -c "import secrets; print(secrets.token_hex(32))"`.

Then start Ollama and run:

```bash
python run.py
```

Open http://localhost:8000 and sign in with GitHub.

There is also a terminal client. It masks personal details the same way, and `--verbose` prints what the model read and what was sent:

```bash
python cli.py "I'm Priya Shah. Who won the most recent F1 race?" --verbose
```

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The 72 tests use a stub PII analyzer, a stubbed agent and a temporary database, so they need neither Ollama nor the spaCy model. They cover the routing parser, the search limit, masking across turns, what each answer reports as sent, OAuth edge cases and database migration.

## API

`POST /ask` takes `{"query": "...", "conversation_id": "optional"}` and returns:

```json
{
  "answer": "The most recent F1 race winner is Max Verstappen...",
  "source": "web_search",
  "conversation_id": "27486492-...",
  "model_query": "I'm <PERSON_1>. Who won the most recent F1 race?",
  "searches": ["F1 recent race winner December 16, 2026"],
  "sources": [{"title": "F1 2026 Season: Results...", "url": "https://..."}],
  "masked": 1,
  "seconds": 27.0
}
```

`source` is `llm`, `web_search` or `moderation`. `searches` holds the queries exactly as they were sent. `model_query` is present only when something was masked.

| Endpoint | |
|---|---|
| `GET /history?limit=10` | Your conversations, newest first (limit 1–100) |
| `GET /history/{id}` | Every message in one conversation, with what was sent for each |
| `DELETE /history/{id}` | Deletes a conversation for good |
| `GET /health` | Status and the model in use |

All routes except `/health` and the sign-in pages need the session cookie.

## Project layout

```
app/
  main.py            FastAPI routes: /ask, /history, /health
  graph.py           LangGraph agent; records the searches and sources of each run
  nodes.py           Routing, search limit, topic-shift detection
  anonymizer.py      Presidio masking and unmasking
  tools/search.py    Tavily search with recency filtering
  auth/              GitHub OAuth and JWT session cookie
  database.py        SQLModel storage and schema migration
  middleware/        Word filter
frontend/            index.html, login.html, static/ (CSS, JS, fonts, SVG artwork)
eval/                Evaluation harness, dataset and saved runs
tests/               pytest suite
scripts/             make_workflow_svg.py (README animation)
cli.py               Terminal client (same masking, no history)
DESIGN.md            Design system
```

## Built with

FastAPI, LangGraph, LangChain and Ollama, Microsoft Presidio with spaCy, Tavily, SQLModel on SQLite, GitHub OAuth with PyJWT, and vanilla HTML, CSS and JavaScript.

## License

No license yet. All rights reserved by the author until one is added.
