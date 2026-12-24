
import os
from dotenv import load_dotenv

load_dotenv()

# LangSmith tracing would upload every question, as typed, to a third party.
os.environ["LANGSMITH_TRACING"] = os.environ["LANGCHAIN_TRACING_V2"] = "false"

OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
# Context window in tokens. Ollama's default (4096 on a 6 GB GPU) can silently
# truncate long search results; 0 means "use Ollama's default".
OLLAMA_NUM_CTX: int = int(os.getenv("OLLAMA_NUM_CTX", "0"))
# For "thinking" models (e.g. qwen3): "false" disables the thinking phase,
# "true" enables it, empty leaves the model's default.
OLLAMA_REASONING: str = os.getenv("OLLAMA_REASONING", "").strip().lower()

TAVILY_API_KEY: str = os.getenv("TAVILY_API_KEY", "").strip()
if TAVILY_API_KEY == "tvly-...":  # the .env.example placeholder
    TAVILY_API_KEY = ""
SEARCH_MAX_RESULTS: int = int(os.getenv("SEARCH_MAX_RESULTS", "5"))
SEARCH_RECENCY_DAYS: int = int(os.getenv("SEARCH_RECENCY_DAYS", "3"))  # only used by SEARCH_MODE=legacy
# Search strategy (see app/tools/search.py). "recency" won the eval in
# eval/README.md; "legacy" and "no_summary" are kept for comparison.
SEARCH_MODE: str = os.getenv("SEARCH_MODE", "recency")

APP_HOST: str = os.getenv("APP_HOST", "127.0.0.1")
APP_PORT: int = int(os.getenv("APP_PORT", "8000"))
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
