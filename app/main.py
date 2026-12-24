import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage, AIMessage
from starlette.middleware.sessions import SessionMiddleware

from app.auth.config import SESSION_SECRET_KEY
from app.auth.dependencies import get_current_user, get_optional_user
from app.auth.routes import router as auth_router
from app.border import inspect
from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_NUM_CTX, TAVILY_API_KEY
from app.database import (
    create_table,
    delete_conversation,
    get_conversations,
    get_messages_by_conversation,
    get_sent_searches,
    save_conversation,
)
from app.dossier import profile
from app.graph import run_agent_traced
from app.logger import logger
from app.middleware.profanity_filter import contains_profanity, MODERATION_REPLY
from app.schemas import Conversation, Dossier, HealthResponse, Message, Outgoing, QueryRequest, QueryResponse

_FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
HISTORY_TURNS = 5   # previous exchanges given to the model as context
GUARDED_TURNS = 50  # previous questions whose private details the border still holds back

# Pages and assets are revalidated on every load (a cheap 304 when unchanged),
# so an edit never leaves a browser running a stale script.
_REVALIDATE = {"Cache-Control": "no-cache"}


class RevalidatedStaticFiles(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(_REVALIDATE)
        return response


def _warm_up() -> None:
    """Load the border's ID checkers and the model now, not during the first question."""
    if not TAVILY_API_KEY:
        logger.warning("TAVILY_API_KEY is not set: questions are answered from the model's own knowledge only.")
    try:
        inspect("warm up", ["warm up"])
        # A generate request without a prompt only loads the model. num_ctx has
        # to match the chat calls, or Ollama reloads it for them.
        payload: dict = {"model": OLLAMA_MODEL}
        if OLLAMA_NUM_CTX > 0:
            payload["options"] = {"num_ctx": OLLAMA_NUM_CTX}
        httpx.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=120).raise_for_status()
        logger.info("warm-up | model ready")
    except httpx.ConnectError:
        logger.warning("Ollama is not running at %s. Start it, or questions will fail.", OLLAMA_BASE_URL)
    except Exception as exc:
        logger.warning("warm-up failed, the first question may be slow or fail: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_table()
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="OmniQuery",
    description=(
        "A research assistant on a local model. Private details are held back from "
        "every web search, and every search that leaves is reported."
    ),
    version="1.0.0",
)

# The page may only talk to this server. Even if something slipped into an
# answer, the browser would refuse to load it from, or send it to, another site.
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
        "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    if request.url.path not in ("/docs", "/redoc"):  # FastAPI loads these from a CDN
        response.headers.update(_HEADERS)
    return response


app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET_KEY)
app.include_router(auth_router)
app.mount("/static", RevalidatedStaticFiles(directory=_FRONTEND / "static"), name="static")


# ── Pages ────────────────────────────────────────────────────────────────────
# get_optional_user checks the user still exists, not just the token signature:
# otherwise a valid cookie for a deleted user bounces between / and /login.

@app.get("/", tags=["Frontend"])
def root(user: dict | None = Depends(get_optional_user)):
    if user is None:
        return RedirectResponse(url="/login", status_code=302)
    return FileResponse(_FRONTEND / "index.html", headers=_REVALIDATE)


@app.get("/login", tags=["Frontend"])
def login_page(user: dict | None = Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(_FRONTEND / "login.html", headers=_REVALIDATE)


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health():
    return HealthResponse(status="ok", model=OLLAMA_MODEL)


# ── History ──────────────────────────────────────────────────────────────────

@app.get("/history", response_model=list[Conversation], tags=["History"])
def history(
    limit: int = Query(10, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
):
    return get_conversations(current_user["id"], limit)


@app.get("/history/{conversation_id}", response_model=list[Message], tags=["History"])
def get_conversation(conversation_id: str, current_user: dict = Depends(get_current_user)):
    messages = get_messages_by_conversation(conversation_id, current_user["id"])
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return messages


@app.delete("/history/{conversation_id}", tags=["History"])
def delete_conversation_route(conversation_id: str, current_user: dict = Depends(get_current_user)):
    if not delete_conversation(conversation_id, current_user["id"]):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"status": "ok", "message": "Conversation deleted"}


# ── Dossier ──────────────────────────────────────────────────────────────────

@app.get("/dossier", response_model=Outgoing, tags=["Dossier"])
def outgoing(current_user: dict = Depends(get_current_user)):
    """Everything your saved questions sent to the search provider."""
    searches, held = get_sent_searches(current_user["id"])
    return {"searches": searches, "held": held}


@app.post("/dossier", response_model=Dossier, tags=["Dossier"])
def dossier(current_user: dict = Depends(get_current_user)):
    """What the local model can work out about you from those searches alone."""
    searches, held = get_sent_searches(current_user["id"])
    try:
        guesses = profile([s["query"] for s in searches])
    except Exception as exc:
        logger.error("Dossier failed: %s", exc)
        raise HTTPException(status_code=503, detail="The local model could not read the searches. Check that Ollama is running.") from exc
    return {"searches": searches, "held": held, "guesses": guesses}


# ── Asking ───────────────────────────────────────────────────────────────────

def _history(conversation_id: str, user_id: int) -> tuple[list, list[str]]:
    """Recent exchanges as model messages, and the older questions as text."""
    try:
        prior = get_messages_by_conversation(conversation_id, user_id, last=GUARDED_TURNS)
    except Exception as exc:
        # Answering without context beats not answering.
        logger.error("Failed to load conversation history: %s", exc)
        return [], []
    older, recent = prior[:-HISTORY_TURNS], prior[-HISTORY_TURNS:]
    messages = [m for msg in recent for m in (HumanMessage(content=msg["query"]), AIMessage(content=msg["answer"]))]
    return messages, [msg["query"] for msg in older]


def _explain(exc: Exception) -> str:
    """A message the user can act on, without internals."""
    if isinstance(exc, (ConnectionError, httpx.ConnectError)):
        return "The local model is not running. Start Ollama, then try again."
    if getattr(exc, "status_code", None) == 404:  # ollama.ResponseError
        return f"The model is not installed. Run: ollama pull {OLLAMA_MODEL}"
    if "out of memory" in str(exc).lower():
        return "The graphics card ran out of memory. Close other apps that use it, then try again."
    return "The agent failed to answer. Please try again."


# Sync (not async) on purpose: the agent and SQLite calls block,
# so FastAPI runs this route in its threadpool instead of on the event loop.
@app.post("/ask", response_model=QueryResponse, tags=["Agent"])
def ask(request: QueryRequest, current_user: dict = Depends(get_current_user)) -> QueryResponse:
    logger.info("POST /ask | query_len=%d", len(request.query))
    conversation_id = request.conversation_id or str(uuid.uuid4())

    if contains_profanity(request.query):
        logger.info("POST /ask | blocked by profanity filter")
        return QueryResponse(answer=MODERATION_REPLY, source="moderation", conversation_id=conversation_id)

    messages, told = _history(request.conversation_id, current_user["id"]) if request.conversation_id else ([], [])
    messages.append(HumanMessage(content=request.query))

    started = time.perf_counter()
    try:
        result = run_agent_traced(messages, told)
    except Exception as exc:
        logger.error("Graph execution failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=_explain(exc)) from exc
    seconds = round(time.perf_counter() - started, 1)

    try:
        save_conversation(
            conversation_id, request.query, result.answer, result.source, current_user["id"],
            searches=result.searches, seconds=seconds,
            sources=result.sources, held=result.held,
        )
    except Exception as exc:
        logger.error("DB save failed: %s", exc)

    logger.info("POST /ask | source=%s | answer length=%d", result.source, len(result.answer))
    return QueryResponse(
        answer=result.answer,
        source=result.source,
        conversation_id=conversation_id,
        searches=result.searches,
        seconds=seconds,
        sources=result.sources,
        held=result.held,
    )
