from typing import NamedTuple

from langchain_core.messages import ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import MessagesState
from langgraph.prebuilt import ToolNode

from app.nodes import agent_node, should_continue
from app.tools.search import web_search
from app.logger import logger

class AgentState(MessagesState):
    # Earlier questions the model no longer sees. Its own old answers may still
    # repeat a name from them, so the border has to know them.
    told: list[str]


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode([web_search]))

    graph.set_entry_point("agent")

    graph.add_conditional_edges(
        "agent",
        should_continue,
        {
            "tools": "tools",
            "__end__": END,
        },
    )

    graph.add_edge("tools", "agent")

    compiled = graph.compile()
    logger.info("LangGraph ReAct agent compiled successfully")
    return compiled

agent_graph = build_graph()


EMPTY_ANSWER = "I couldn't generate an answer. Please try rephrasing your question."


class AgentResult(NamedTuple):
    answer: str
    source: str          # "web_search" if a search left the machine, else "llm"
    searches: list[str]  # queries that left the machine, exactly as sent
    sources: list[dict] = []  # {"title", "url"} of the results the model read
    held: list[str] = []      # kinds of private detail the border held back


MAX_SOURCES = 5


def run_agent_traced(messages: list, told: list[str] | None = None) -> AgentResult:
    """
    Run the agent on a message list. Blocking: call it from a sync route or a
    worker thread.

    *told* holds older questions from the same conversation, for the border only.

    Only messages produced in this run are inspected, so tool calls from
    earlier turns in *messages* are not reported again.
    """
    final_state: dict = agent_graph.invoke({"messages": messages, "told": told or []})
    out = final_state.get("messages", [])
    new = out[len(messages):]
    answer = out[-1].content if out else ""
    if not isinstance(answer, str) or not answer.strip():
        answer = EMPTY_ANSWER
    # web_search attaches a record of what crossed the border to each result.
    records = [m.artifact for m in new if isinstance(m, ToolMessage) and m.artifact]
    searches = [r["sent"] for r in records if r["sent"]]
    sources = {s["url"]: s for r in records for s in r["sources"]}
    held = dict.fromkeys(kind for r in records for kind in r["held"])
    return AgentResult(
        answer, "web_search" if searches else "llm", searches, list(sources.values())[:MAX_SOURCES], list(held)
    )
