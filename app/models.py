"""
SQLModel ORM table definitions for OmniQuery.

Two tables:
  - users          → User
  - conversations  → ConversationMessage
"""
from typing import Optional
from sqlmodel import Field, SQLModel

class User(SQLModel, table=True):
    __tablename__ = "users"
    id: Optional[int] = Field(default=None, primary_key=True)
    github_id: int = Field(unique=True, nullable=False, index=True)
    login: str = Field(nullable=False)
    email: Optional[str] = Field(default=None)
    name: Optional[str] = Field(default=None)
    avatar_url: Optional[str] = Field(default=None)
    created_at: Optional[str] = Field(default=None)
    last_login: Optional[str] = Field(default=None)

class ConversationMessage(SQLModel, table=True):
    __tablename__ = "conversations"
    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: str = Field(nullable=False, index=True)
    query: str = Field(nullable=False)
    answer: str = Field(nullable=False)
    source: str = Field(nullable=False)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    timestamp: Optional[str] = Field(default=None)
    # JSON list of the search queries that left the machine for this answer.
    searches: Optional[str] = Field(default=None)
    masked: int = Field(default=0)  # no longer used, but NOT NULL in existing databases
    seconds: Optional[float] = Field(default=None)
    sources: Optional[str] = Field(default=None)      # JSON list of {title, url}
    held: Optional[str] = Field(default=None)         # JSON list of the kinds of detail held back
