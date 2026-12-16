from typing import Literal, Optional
from pydantic import BaseModel, Field

class QueryRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The question or prompt from the user.",
        examples=["What is the latest news about AI?"],
    )
    conversation_id: Optional[str] = None

class QueryResponse(BaseModel):
    answer: str = Field(..., description="The final answer to the user's query.")
    source: Literal["llm", "web_search", "moderation"] = Field(
        ...,
        description="Indicates whether the answer came from the LLM directly or from a web search.",
    )
    conversation_id: str = Field(..., description="The ID of the conversation.")
    searches: list[str] = Field(
        default_factory=list,
        description="Search queries that left the machine, exactly as sent (personal details already masked).",
    )
    masked: int = Field(0, description="Number of personal details replaced with placeholders before the model saw them.")
    seconds: float | None = Field(None, description="Time the agent took to answer, in seconds.")
    model_query: str | None = Field(None, description="The question as the model read it, when personal details were masked.")
    sources: list[dict] = Field(default_factory=list, description="Web results the model read: title and url.")

class HealthResponse(BaseModel):
    status: str = "ok"
    model: str = ""

class Conversation(BaseModel):
    conversation_id: str
    first_query: str
    last_updated: str

class Message(BaseModel):
    query: str
    answer: str
    source: str
    timestamp: str
    searches: list[str] = []
    masked: int = 0
    seconds: float | None = None
    model_query: str | None = None
    sources: list[dict] = []