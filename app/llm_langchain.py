
from urllib.parse import urlparse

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

# Questions reach the model as typed, on the promise that it runs here.
if OLLAMA_MODEL.endswith("cloud") or urlparse(OLLAMA_BASE_URL).hostname not in (
    "localhost", "127.0.0.1", "::1", "host.docker.internal"
):
    logger.warning("The model is NOT on this machine (%s at %s): questions leave it unprotected.",
                   OLLAMA_MODEL, OLLAMA_BASE_URL)

chat_llm = ChatOllama(
    base_url=OLLAMA_BASE_URL,
    model=OLLAMA_MODEL,
    temperature=0.2,
    **_extra,
)


def make_extractor(schema: dict) -> ChatOllama:
    """The same local model, made to answer with JSON matching *schema*."""
    return chat_llm.model_copy(update={"temperature": 0, "format": schema})
