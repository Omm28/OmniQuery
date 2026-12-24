import json
import re
from typing import Literal

from langchain_core.messages import SystemMessage, AIMessage, HumanMessage, ToolMessage

from app.border import inspect
from app.llm_langchain import chat_llm, make_extractor
from app.tools.search import web_search
from app.logger import logger
from datetime import date, timedelta

AGENT_SYSTEM_PROMPT = """\
You are an AI research assistant with access to external tools.

CURRENT DATE: {today_date}
YESTERDAY'S DATE: {yesterday_date}

Date resolution rules (follow these exactly when constructing search queries):
- "today" or "tonight"            → {today_date}
- "yesterday" or "last night"     → {yesterday_date}
- "this week"                     → week containing {today_date}
Always use the resolved calendar date (e.g. "{yesterday_date}") in your search query — never the word "yesterday" or "last night".

Your job is to provide accurate, clear, and reliable answers.

## SEARCH STRATEGY

You have a `web_search` tool for real-time data. Use it wisely:

1. **CALL THE TOOL for**:
   - News, sports scores, current prices (crypto/stocks).
   - Events occurring around {today_date} or {yesterday_date}.
   - Any fact that changes frequently.

2. **DO NOT CALL THE TOOL for**:
   - Greetings/Small talk ("Hi", "How's it going?").
   - Static facts ("What is TCP/UDP?", "Distance to the moon").
   - Logic, Math, or Code ("Write a python script", "2+2").
   - Summarizing the current conversation.

### Examples:
- User: "Hi there!" -> **No Search**. Response: "Hello! How can I help you today?"
- User: "TCP vs UDP" -> **No Search**. Response: "TCP is connection-oriented, while UDP is..."
- User: "IPL score" -> **Search**. Query: "IPL {year} match result {today_date}"

---

## RESEARCH GUIDELINES

When researching recent events:
- **Check Dates**: Favor results with recent dates (e.g., `[2026-04-08]`). 
- **Filter Archives**: Ignore results with years like `/2020` or `/2022` in the URL if the event is current.
- **Fail Gracefully**: If no recent results are found, say "I couldn't find a reliable recent update." Do not hallucinate.

---

## RESPONSE STYLE

- **Direct & Concise**: Don't mention your training data or knowledge cutoff.
- **Citations**: For search results, use `[Name](URL)` format in a bulleted list.
- **Accuracy**: Treat search results as the source of truth for current events.

---
"""

CONTEXT_MANAGEMENT_PROMPT = """\
## CONTEXT ISOLATION — CURRENT QUERY IS STANDALONE

The user has switched to a new, unrelated topic.

For this query you MUST:
- Treat it as a completely fresh, independent request.
- Do NOT carry over any specific entities from earlier in the conversation
  (e.g. names, teams, scores, dates, locations, products, companies).
- Formulate any tool/search queries using ONLY what the user just asked.
- Do NOT assume that pronouns or ambiguous references in the new query refer
  to anything discussed previously.

If an entity is not explicitly stated in the current query, do not invent or
infer it from prior context.
"""

_STOPWORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "shall", "can", "to", "of", "in", "on",
        "at", "for", "by", "with", "about", "and", "or", "but", "if", "that",
        "this", "it", "its", "what", "who", "how", "when", "where", "me",
        "my", "i", "you", "your", "we", "our", "they", "their", "tell",
        "give", "get", "show", "latest", "recent", "new", "now",
    }
)

def _keywords(text: str) -> set[str]:
    """Return a set of meaningful lowercase words from *text*."""
    words = re.findall(r"[a-zA-Z0-9']+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 2}

def _detect_topic_shift(messages: list) -> bool:
    """
    Return True when the current (last) HumanMessage shares very few keywords
    with the immediately preceding HumanMessage.

    Strategy — Overlap coefficient on non-stopword tokens:
        overlap = |A ∩ B| / min(|A|, |B|)

      * >= 0.20  → same topic (no injection needed)
      *  < 0.20  → topic shift detected (inject CONTEXT_MANAGEMENT_PROMPT)

    Uses only human↔human comparison (not against the AI response) so that a
    short new query is never unfairly penalised against a long prior AI answer.

    Only fires when there is at least one prior human turn to compare against.
    """
    human_msgs = [m for m in messages if isinstance(m, HumanMessage)]
    if len(human_msgs) < 2:
        return False

    current_kw = _keywords(human_msgs[-1].content)
    prior_kw   = _keywords(human_msgs[-2].content)

    if not current_kw or not prior_kw:
        return False

    intersection = current_kw & prior_kw
    overlap = len(intersection) / min(len(current_kw), len(prior_kw))

    return overlap < 0.20

_llm_with_tools = chat_llm.bind_tools([web_search])

DIRECT_ANSWER_PROMPT = """\
You are a helpful AI assistant. Answer the user's question directly and concisely
using your own knowledge. Do not mention search tools, web searches, or any inability
to access the internet. Just answer naturally.

Today is {today_date}.
"""

# Searches allowed per question. After this the model must answer from the
# results it has; otherwise a model that keeps searching hits LangGraph's
# recursion limit and the user gets an error instead of an answer.
MAX_SEARCHES = 3

SEARCH_LIMIT_PROMPT = """\
You have reached the search limit for this question. Do not search again.
Answer now using the search results above. If they do not contain the answer,
say so plainly.
"""

# Models are trained to back away from personal details, and now and then refuse
# a harmless question because of them. Telling the model not to made it refuse
# more often, so a refused question is asked again without the details.
_REFUSAL = re.compile(
    r"^\W*(?:i'm sorry,? (?:but )?)?i (?:can't|cannot|can not|won't|am unable to|'m unable to) "
    r"(?:help|assist|provide|fulfill|answer|discuss|share|engage)", re.IGNORECASE)


def _without_private_details(question: str) -> str | None:
    """The question minus names, addresses and numbers, or None if that changes nothing."""
    cleaned = inspect(question, [question]).sent
    return cleaned if cleaned != question else None


# ── Search or not ────────────────────────────────────────────────────────────
# Every search leaves the machine, so a needless one is a needless leak. The
# first version of this step sent "What is the capital of France?" to the web.

# Words that plainly mean "now" settle it without asking the model.
_NOW = re.compile(
    r"\b(?:today|tonight|tomorrow|yesterday|last night|right now|currently|current|latest|newest"
    r"|this (?:week|weekend|month|year|season)|last (?:week|weekend|month)|weather|forecast|news"
    r"|live score|stock price|share price|exchange rate)\b", re.IGNORECASE)

ROUTER_PROMPT = """\
Sort the message into one kind.

task: write, rewrite, translate, explain, summarise, calculate, code, advice, how-to, thanks or small talk.
fixed: a fact that stays the same every year: history, geography, science, definitions, rules of a game, books and art, records of retired people, who won in a named past year.
current: a fact that can change or is recent: who holds a job, results, tables and schedules, prices, products, releases, laws and deadlines, events, strikes, outages, anything about a living person's latest work.

"What is the capital of Peru?" -> fixed
"How many Olympic medals did Carl Lewis win?" -> fixed
"who won the 1998 World Cup" -> fixed
"explain inflation" -> task
"write a poem for Asha" -> task
"who is the president of Brazil" -> current
"train strike in Delhi" -> current
"when is the next Marvel film" -> current"""
_router = make_extractor({
    "type": "object",
    "properties": {"kind": {"type": "string", "enum": ["task", "fixed", "current"]}},
    "required": ["kind"],
})


def needs_search(query: str) -> bool:
    """Whether *query* asks for something that changes, so it needs the web."""
    year = date.today().year
    if _NOW.search(query) or re.search(rf"\b(?:{year - 1}|{year}|{year + 1}|{year + 2})\b", query):
        logger.info("agent_node | router=now")
        return True
    reply = _router.invoke([SystemMessage(content=ROUTER_PROMPT), HumanMessage(content=f'Message: "{query}"')]).content
    kind = json.loads(reply)["kind"]
    logger.info("agent_node | router=%s", kind)
    return kind == "current"


# "what about Germany?", "who coaches them?": means nothing without the question before.
_FOLLOW_UP = re.compile(
    r"^\W*(?:and|but|so|what about|how about)\b|\b(?:he|she|they|it|his|her|hers|their|its|him|them|there|that|those)\b", re.IGNORECASE)


def _in_context(questions: list[str]) -> str:
    """The latest question, together with the previous one if it leans on it."""
    if not questions:
        return ""
    latest = questions[-1]
    if len(questions) > 1 and len(latest.split()) <= 8 and _FOLLOW_UP.search(latest) and not re.match(r"\W*(?:ok|okay|thanks|thank you|great|cool)\b", latest, re.IGNORECASE):
        return f"{questions[-2]} {latest}"
    return latest


# An answer from memory that admits the model does not know.
_UNSURE = re.compile(
    r"\b(?:i (?:don't|do not) have (?:any |enough |specific )?(?:information|details|data|knowledge)"
    r"|i'm not (?:aware|sure|familiar)|i am not (?:aware|sure)|i (?:don't|do not) know|i couldn't find"
    r"|(?:has|have) not (?:yet )?(?:been|taken|happened|occurred)|(?:hasn't|haven't) (?:yet )?(?:been|taken|happened|occurred)"
    r"|(?:my|last) (?:knowledge|training|update)|as of my)\b", re.IGNORECASE)


def _searches_this_turn(messages: list) -> int:
    """Number of tool results since the last human message."""
    count = 0
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            break
        if isinstance(m, ToolMessage):
            count += 1
    return count


def _agent_prompt(today: date) -> str:
    return AGENT_SYSTEM_PROMPT.format(
        today_date=today.strftime("%B %d, %Y"),
        yesterday_date=(today - timedelta(days=1)).strftime("%B %d, %Y"),
        year=today.year,
    )


def agent_node(state: dict) -> dict:
    history = list(state["messages"])

    # On a topic change, tell the model to set earlier turns aside. It goes
    # right before the latest question, which stays put during tool rounds.
    if _detect_topic_shift(history):
        logger.info("agent_node | topic shift detected, isolating the new question")
        latest = max(i for i, m in enumerate(history) if isinstance(m, HumanMessage))
        history.insert(latest, SystemMessage(content=CONTEXT_MANAGEMENT_PROMPT))

    llm = _llm_with_tools
    use_tool_prompt = True
    if isinstance(history[-1], ToolMessage):
        if _searches_this_turn(history) >= MAX_SEARCHES:
            logger.info("agent_node | search limit (%d) reached, answering without tools", MAX_SEARCHES)
            history.append(SystemMessage(content=SEARCH_LIMIT_PROMPT))
            llm = chat_llm
    else:
        question = _in_context([str(m.content) for m in history if isinstance(m, HumanMessage)])
        if not needs_search(question):
            # A lean, tool-free prompt, so the model doesn't narrate search
            # workflows for simple questions.
            llm, use_tool_prompt = chat_llm, False

    today = date.today()
    if use_tool_prompt:
        prompt = _agent_prompt(today)
    else:
        prompt = DIRECT_ANSWER_PROMPT.format(today_date=today.strftime("%A, %B %d, %Y"))
    messages = [SystemMessage(content=prompt)] + history

    logger.info("agent_node | invoking LLM | message_count=%d", len(messages))
    response: AIMessage = llm.invoke(messages)
    if isinstance(history[-1], HumanMessage) and not response.tool_calls and _REFUSAL.match(str(response.content).replace("’", "'")):
        if cleaned := _without_private_details(str(history[-1].content)):
            logger.info("agent_node | refused over private details, asking again without them")
            response = llm.invoke([*messages[:-1], HumanMessage(content=cleaned)])
    if not use_tool_prompt and _UNSURE.search(str(response.content).replace("’", "'")):
        logger.info("agent_node | does not know, allowing a search after all")
        prompt = _agent_prompt(today)
        response = _llm_with_tools.invoke([SystemMessage(content=prompt), *history])
    logger.info("agent_node | tool_calls=%d", len(response.tool_calls))
    return {"messages": [response]}


def should_continue(state: dict) -> Literal["tools", "__end__"]:
    return "tools" if state["messages"][-1].tool_calls else "__end__"
