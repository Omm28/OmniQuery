import re
from typing import NamedTuple

from langgraph.graph import StateGraph, END
from langgraph.graph.message import MessagesState
from langgraph.prebuilt import ToolNode

from app.nodes import agent_node, should_continue
from app.tools.search import web_search
from app.logger import logger

def build_graph() -> StateGraph:
    graph = StateGraph(MessagesState)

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
    source: str          # "web_search" if a tool ran, else "llm"
    searches: list[str]  # queries sent to the search tool, exactly as sent
    sources: list[dict] = []  # {"title", "url"} of the results the model read


_RESULT_TITLE = re.compile(r"^\[\d+\] (.*?)(?: \[[^\]]*\])?$")
MAX_SOURCES = 5


def _sources_from(tool_outputs: list[str]) -> list[dict]:
    """Pull result titles and URLs out of web_search's formatted output."""
    found: list[dict] = []
    seen: set[str] = set()
    for text in tool_outputs:
        title = ""
        for line in text.splitlines():
            match = _RESULT_TITLE.match(line)
            if match:
                title = match.group(1).strip()
            elif line.startswith("Source: "):
                url = line[len("Source: "):].strip()
                if url.startswith(("https://", "http://")) and url not in seen:
                    seen.add(url)
                    found.append({"title": title or url, "url": url})
                title = ""
    return found[:MAX_SOURCES]


def run_agent_traced(messages: list) -> AgentResult:
    """
    Run the agent on a message list. Blocking: call it from a sync route or a
    worker thread.

    Only messages produced in this run are inspected, so tool calls from
    earlier turns in *messages* are not reported again.
    """
    from langchain_core.messages import AIMessage, ToolMessage

    final_state: dict = agent_graph.invoke({"messages": messages})
    out = final_state.get("messages", [])
    new = out[len(messages):]
    answer = out[-1].content if out else ""
    if not isinstance(answer, str) or not answer.strip():
        answer = EMPTY_ANSWER
    searches = [
        str(call.get("args", {}).get("query", ""))
        for m in new if isinstance(m, AIMessage)
        for call in (m.tool_calls or [])
    ]
    tool_outputs = [m.content for m in new if isinstance(m, ToolMessage) and isinstance(m.content, str)]
    return AgentResult(
        answer, "web_search" if tool_outputs else "llm", [q for q in searches if q], _sources_from(tool_outputs)
    )


def run_agent(messages: list) -> tuple[str, str]:
    """Run the agent and return ``(answer, source)``; see run_agent_traced."""
    result = run_agent_traced(messages)
    return result.answer, result.source
