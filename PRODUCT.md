# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary: recruiters and hiring managers looking at OmniQuery as a portfolio project. They open the running demo or its screenshots and judge the engineering and product craft within a minute or two. Secondary: the author, who uses it to ask everyday questions (sports results, news, quick facts).

## Product Purpose
A research assistant that answers questions with a local language model and decides per question whether to answer from the model's own knowledge or run a live web search. Success: a visitor understands within seconds what it does and why it is built the way it is, and a real question gets a sourced answer.

## Positioning
Private by design. The model runs locally through Ollama and reads the question as typed. Every search query it writes is inspected at the border (`app/border.py`) before it leaves: names, contact details, ID numbers, keys and street addresses are taken out. Only the cleaned query leaves the machine. The dossier (`app/dossier.py`) then shows what those queries still give away.

## Operating Context
Desktop browser, usually a laptop. Single-user sessions; conversations persist per GitHub account. Answers take roughly 5 to 30 seconds on the author's RTX 2060 laptop, longer when a search runs.

## Capabilities and Constraints
- GitHub OAuth sign-in; JWT cookie session (60 minutes by default).
- Chat with per-user conversation history: list, open, delete, start new.
- Each answer carries a source: `llm` (model knowledge), `web_search` (Tavily search ran), or `moderation` (blocked by the word filter).
- Answers are Markdown and may include links and code blocks.
- No streaming: the whole answer arrives at once after a wait.
- Frontend is plain HTML, CSS and JavaScript served by FastAPI; no build step.
- Model: llama3.1:8b by default (configurable). Search: Tavily.

## Brand Commitments
- Name: OmniQuery. Everything visual is open to change.

## Evidence on Hand
- Evaluation results in `eval/README.md` (54-question suite, per-model comparison on an RTX 2060).
- Screenshots of the previous UI in `assets/`.
- No testimonials, users, or usage numbers exist; do not invent them.

## Product Principles
- Show where an answer came from: model knowledge or the web, with links.
- Keep the privacy mechanism visible and truthful, never decorative.
- Honest about limits: a local 8B model is slow and sometimes wrong.
- The interface should read as built with care by an engineer, not generated.
