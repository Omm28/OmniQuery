
from langchain_ollama import ChatOllama

from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_NUM_CTX, OLLAMA_REASONING
from app.logger import logger

_extra: dict = {}
if OLLAMA_NUM_CTX > 0:
    _extra["num_ctx"] = OLLAMA_NUM_CTX
if OLLAMA_REASONING in ("true", "false"):
    _extra["reasoning"] = OLLAMA_REASONING == "true"

logger.info(
    "Initialising ChatOllama | base_url=%s | model=%s | options=%s",
    OLLAMA_BASE_URL, OLLAMA_MODEL, _extra,
)

chat_llm = ChatOllama(
    base_url=OLLAMA_BASE_URL,
    model=OLLAMA_MODEL,
    temperature=0.2,
    **_extra,
)
