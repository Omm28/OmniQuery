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
        description="Search queries that left the machine, exactly as sent.",
    )
    seconds: float | None = Field(None, description="Time the agent took to answer, in seconds.")
    sources: list[dict] = Field(default_factory=list, description="Web results the model read: title and url.")
    held: list[str] = Field(default_factory=list, description="Kinds of private detail the border kept out of the searches.")

class SentSearch(BaseModel):
    query: str
    timestamp: str

class Outgoing(BaseModel):
    searches: list[SentSearch] = Field(..., description="Every search still in your history, oldest first.")
    held: dict[str, int] = Field(..., description="Kind of private detail, and how many questions it was kept back from.")

class Guess(BaseModel):
    topic: str
    guess: str
    sureness: Literal["strong", "likely", "weak"]
    searches: list[int] = Field(..., description="Positions in the search list that support the guess.")

class Dossier(Outgoing):
    guesses: list[Guess]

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
    seconds: float | None = None
    sources: list[dict] = []
    held: list[str] = []
