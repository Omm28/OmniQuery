# OmniQuery

**A local AI research assistant that shows you exactly what leaves your machine, and what a stranger could learn from it.**

[![tests](https://github.com/Omm28/OmniQuery/actions/workflows/tests.yml/badge.svg)](https://github.com/Omm28/OmniQuery/actions/workflows/tests.yml)

<p align="center">
  <a href="https://cdn.jsdelivr.net/gh/Omm28/OmniQuery@6e73ea6/assets/omniquery-ad.mp4"><img src="./assets/omniquery-ad.gif" alt="A question is typed: My name is Bruce Wayne and I live at 42 MG Road, Bangalore 560001. Any music festivals nearby this month? The name, street and postcode are blacked out. At the border between the laptop and the web they are turned back, and only the search, music festivals near Bangalore December 2026, gets out and is stamped EXIT." width="100%"></a>
  <br><sub><a href="https://cdn.jsdelivr.net/gh/Omm28/OmniQuery@6e73ea6/assets/omniquery-ad.mp4">Watch the whole film</a> (39 s, with sound) · <a href="./assets/ad">how it was made</a></sub>
</p>

The model runs on your own computer, so it can read your question as you typed it. The only thing that ever leaves is a web search, and each one is inspected first: private details come out, and what went is stamped on the answer. Then OmniQuery turns on itself and tells you what those searches still give away.

![A conversation in OmniQuery: the question contains a name and street address, a line shows both were kept on the laptop, and a red EXIT stamp shows the search that left, with only the city in it](./assets/conversation.png)

## The border

Most "chat with search" apps send everything you type to someone else's servers. Here the model runs on your own GPU through [Ollama](https://ollama.com/), and a question only involves the web when the model decides it needs a search. That search is the one risky moment, so that is where the guard stands.

![Animation: a question with a name and address is typed on the laptop, the local model writes a search query containing the address, the border removes it, only the cleaned query crosses to the web and gets an EXIT stamp, sources come back, and the answer appears with a record of what left](./assets/workflow.svg)

A real example, from the screenshot above:

```
You type:    My name is Bruce Wayne and I live at 42 MG Road, Bangalore 560001.
             Any music festivals nearby this month?
Search sent: music festivals near Bangalore December 2026
Kept here:   name, address
```

Two checks decide what is private:

1. **Rules** catch things with a recognisable shape: emails, phone and card numbers, ID numbers, API keys, passwords, dates of birth, street addresses, and introductions like "my name is". [Microsoft Presidio](https://microsoft.github.io/presidio/) supplies the checksum-validated ones.
2. **The local model** handles what needs reading. "My wife Ananya" is private; "Max Verstappen" is not. It can only point at words you typed, and it takes about a second.

If nothing worth searching is left, the search is refused. If the check itself fails, the search is refused too. Details you mentioned earlier in a conversation stay guarded in later questions.

### Does it work

`eval/border.json` holds 177 cases: people introducing themselves, disguised names, leaked keys, several languages, and plenty of harmless questions that must pass untouched. 28 of them were written after the border was finished and scored once, so it wasn't tuned to them:

| On the 28 held-out questions | Private detail got out | Search was damaged |
|---|---|---|
| No protection | 16 of 16 | 0 of 28 |
| Masking before the model (how this project used to work) | 7 of 16 | 10 of 28 |
| **The border** | **2 of 16** | **1 of 28** |

The old approach masked every name and place before the model read the question. It turned "What is the capital of France?" into "What is the capital of `<LOCATION_1>`?" and could not answer it. The border's two leaks were "Tanvi Deshpande this side" and a password written without "is". Both are fixed now, and none of the 112 private cases leaks today, but the score above is the first one, because fixing a test you have seen proves little. This is a small test written by the author, so treat it as a check, not a guarantee. Run it yourself with `python eval/run_border.py`; it sends nothing.

## The dossier

Hiding your name is not the same as hiding you. The border can't disguise what a search is *about*, so OmniQuery shows you what is left over. Open **What your searches reveal** and the local model plays the snoop: it gets only the searches that left, and has to say who you are and which searches gave it away.

![The dossier page: four guesses about a made-up person, such as "They have diabetes", each listed with the exact searches that revealed it](./assets/dossier.png)

That is a made-up person and seven searches, none of which contains a name. The guesses are made on your machine and never saved.

`eval/dossier.json` holds 11 made-up people with known secrets. On the 6 it was not tuned on, the snoop found **9 of 12 secrets**, and gave neither of the 2 ordinary people a health, family, money or beliefs secret. It does get things wrong: one weather search was enough for it to decide someone lived in Mumbai. An 8B model on a laptop did this, so assume a search company can do better. Run it with `python eval/run_dossier.py`.

## What stays and what leaves

| | Where it goes |
|---|---|
| Your question, as typed | The local model, and a SQLite file on this machine |
| A web search query | [Tavily](https://tavily.com/), after the border has inspected it |
| Your browser | Only this app. A [content security policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP) blocks the page from loading or sending anything elsewhere, and only links to pages the model really read can be clicked |

## Every search is stamped

When an answer used the web, it carries a red **EXIT** stamp with the exact query that left the laptop, plus the date and time. Underneath are the pages the model read, as links. An answer the model gave from its own knowledge gets no stamp, and its passport-style code line ends in `NOTHING<LEFT<THIS<LAPTOP`. The stamp is built from what was actually sent, not from what the model asked for.

## Limits worth knowing

- **The border hides who you are, not what you ask.** A search about an illness still tells Tavily that someone asked about it, and several searches together can say more than any one of them. The dossier shows you how much.
- **Cities are allowed through**, because weather and local news need them. Streets and postcodes are not.
- **It can miss things.** The test above is small, and unusual phrasing can slip past.
- **History is stored as you typed it**, in a local file, so anyone with access to the machine can read it.
- **It only holds if the model is local.** Point `OLLAMA_BASE_URL` at another machine and questions travel there unprotected; the app logs a warning.
- **GitHub sign-in is optional.** If you turn it on, GitHub learns that you used the app. Your questions are never sent there.

## Screens

| New question | Sign in (optional) |
|---|---|
| ![The empty page: three steps explaining answering, the border check and stamping, a dashed "No exits yet" stamp space, and example questions](./assets/new-question.png) | ![The sign-in page, styled as a passport data page listing the model, the search provider, the privacy approach and what leaves the machine](./assets/sign-in.png) |

<img src="./assets/mobile.png" alt="The same conversation on a phone" width="300" align="right" />

The design borrows from a passport, because that's what a privacy boundary is: the conversation stays on the inside pages, and anything that crosses the border gets stamped. A navy cover holds your history, the pages are security paper, and red ink appears only for what left the machine and for what was held back. Each answer ends in a machine-readable line like the bottom of a passport page, recording what happened: `WEB<<1<SEARCH<<25DEC2026<<KEPT<2`.

The design system is written up in [DESIGN.md](DESIGN.md). The interface is plain HTML, CSS and JavaScript, with no build step, self-hosted fonts and no third-party scripts.

<br clear="right" />

## How it works

```mermaid
flowchart LR
    Q[Your question] --> F[Word filter]
    F --> R{Local model:<br/>needs the web?}
    R -- no --> L[Answer from<br/>the model]
    R -- yes --> W[Model writes<br/>a search query]
    W --> B{Border:<br/>private details?}
    B -- cleaned --> S[Tavily search]
    B -- nothing left --> X[Search refused]
    S --> L2[Model reads results<br/>up to 3 searches]
    X --> L2
    L --> V[Answer, sources<br/>and EXIT stamp]
    L2 --> V
    V --> D[(SQLite)]
```

The animation above is generated by `scripts/make_workflow_svg.py` (plain SVG, no dependencies).

The agent is a [LangGraph](https://langchain-ai.github.io/langgraph/) ReAct loop. First it sorts the question: a task, a fixed fact, or something that changes. Only the last kind may search. If it is one, the model gets a `web_search` tool and may call it up to three times before it must answer. If the model answers from memory but admits it doesn't know, it gets to search after all. Questions about recent events ("today", "this week", "latest") are searched in recent news only; others search the whole web. When you change subject, a topic-shift check tells the model to set the earlier turns aside, so details from one question don't bleed into the next. Lines in a web page that give orders to the assistant ("ignore previous instructions") are dropped before the model reads them.

## How accurate is it

`eval/` holds an end-to-end evaluation: 54 questions run against the real model and real search. There are 18 general-knowledge questions, 20 about named 2025–26 events, and 16 hard ones that match what people actually ask ("Monday Night Football score this week", "Arsenal's next match"). Every failure is traced to a stage: the routing decision, the query the model wrote, the search results, or the model's reading of them.

With `llama3.1:8b` on an RTX 2060 (6 GB):

| Questions | Correct | Went to the web |
|---|---|---|
| General knowledge | 18 of 18 | 0 of 18 |
| Named recent events | 19 of 20 | 19 of 20 |
| Hard, recent sports and live results (16 December) | 75–81% | all |

The first two rows are from 24 December 2026, on the current code. The hard questions are about "this week", so their answers were only checkable on the day they were written.

The middle column was always good. The last one wasn't: an earlier version sent 13 of the 18 general-knowledge questions to the web, "What is the capital of France?" included. For a tool like this, a needless search is a needless leak. Those questions now take about 2 seconds instead of 6. The one miss is "Who was named MVP of Super Bowl LX?": the model doesn't recognise that the game is newer than its training, and answers wrongly from memory.

The full method, the comparison with three Qwen models, and the search fixes the eval led to are in [eval/README.md](eval/README.md).

## Running it

You need Python 3.10+ and [Ollama](https://ollama.com/). An 8B model runs best on a GPU with 6 GB or more (everything here was measured on an RTX 2060). Older GPUs and CPU-only machines work too, just more slowly.

```bash
git clone https://github.com/Omm28/OmniQuery.git
cd OmniQuery
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.1:8b
cp .env.example .env
python run.py
```

Open http://localhost:8000. There is no account to make: the app has one user, whoever is at the computer, and refuses requests from anywhere else.

To turn on web search, put a free [Tavily](https://tavily.com/) key in `.env` as `TAVILY_API_KEY`. Without one, OmniQuery answers from the model alone and nothing leaves at all.

<details>
<summary>Letting several people sign in with GitHub</summary>

Create an OAuth app at [github.com/settings/developers](https://github.com/settings/developers) with the callback URL `http://localhost:8000/auth/callback`, then fill in `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` and `JWT_SECRET_KEY` in `.env`. Each person sees only their own conversations. Conversations from before you turned this on stay in the database but belong to no GitHub account.

Only the public GitHub profile is read. The app never asks for your email address.
</details>

There is also a terminal client behind the same border. `--verbose` prints what was sent and what was held back:

```bash
python cli.py "I'm Bruce Wayne. Who won the most recent F1 race?" --verbose
```

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a stubbed model and a temporary database, so they need neither Ollama nor any keys. They cover the border (including that a refused search never reaches the search API), the dossier's evidence rule, who may connect, what the page may load, what each answer reports as sent, sign-in edge cases and database migration.

## API

`POST /ask` takes `{"query": "...", "conversation_id": "optional"}` and returns:

```json
{
  "answer": "The most recent F1 race winner is Max Verstappen...",
  "source": "web_search",
  "conversation_id": "27486492-...",
  "searches": ["F1 recent race winner December 16, 2026"],
  "sources": [{"title": "F1 2026 Season: Results...", "url": "https://..."}],
  "held": ["name"],
  "seconds": 27.0
}
```

`source` is `llm`, `web_search` or `moderation`. `searches` holds the queries exactly as they were sent. `held` lists the kinds of private detail that stayed on the machine.

| Endpoint | |
|---|---|
| `GET /history?limit=10` | Your conversations, newest first (limit 1–100) |
| `GET /history/{id}` | Every message in one conversation, with what was sent for each |
| `DELETE /history/{id}` | Deletes a conversation for good |
| `GET /dossier` | Every search that left, and how often each kind of detail was held back |
| `POST /dossier` | The same, plus what the local model works out from it |
| `GET /health` | Status and the model in use |

With GitHub sign-in on, all routes except `/health` and the sign-in pages need the session cookie. Without it, they answer only this computer.

## Project layout

```
app/
  main.py            FastAPI routes: /ask, /history, /dossier, /health
  graph.py           LangGraph agent; records the searches and sources of each run
  nodes.py           Routing, search limit, topic-shift detection
  border.py          Inspects every search before it leaves
  dossier.py         Guesses what your searches reveal about you
  tools/search.py    Tavily search with recency filtering
  auth/              Local single-user mode; optional GitHub sign-in
  database.py        SQLModel storage and schema migration
  middleware/        Word filter
frontend/            index.html, login.html, static/ (CSS, JS, fonts, SVG artwork)
eval/                Accuracy and leak tests, datasets and saved runs
tests/               pytest suite
scripts/             make_workflow_svg.py (README animation)
cli.py               Terminal client (same border, no history)
DESIGN.md            Design system
```

## Built with

FastAPI, LangGraph, LangChain and Ollama, Microsoft Presidio, Tavily, SQLModel on SQLite, and vanilla HTML, CSS and JavaScript.

## License

[MIT](LICENSE). The bundled fonts, Public Sans and B612 Mono, keep their own license, the [SIL Open Font License](https://openfontlicense.org/).
