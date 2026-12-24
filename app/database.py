"""
Database layer — powered by SQLModel (SQLAlchemy 2 + Pydantic).
All public functions return plain dicts. Conversation reads and deletes are
always scoped to one user.
"""

import json
import os
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import delete, text
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import ConversationMessage, User
from app.logger import logger

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("OMNIQUERY_DB_PATH", os.path.join(BASE_DIR, "omniquery.db"))

_engine = create_engine(
    f"sqlite:///{DB_PATH}",
    echo=False,
    connect_args={"check_same_thread": False},
)

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

# Columns added after the first release. create_all() never alters an existing
# table, so older databases get them here.
_ADDED_COLUMNS = {
    "searches": "TEXT",
    "masked": "INTEGER NOT NULL DEFAULT 0",  # unused; NOT NULL in existing databases
    "seconds": "REAL",
    "sources": "TEXT",
    "held": "TEXT",
}


def create_table() -> None:
    SQLModel.metadata.create_all(_engine)
    with _engine.begin() as conn:
        existing = {row[1] for row in conn.execute(text("PRAGMA table_info(conversations)"))}
        for name, ddl in _ADDED_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE conversations ADD COLUMN {name} {ddl}"))
                logger.info("SQLModel | added column conversations.%s", name)
    logger.info("SQLModel | tables verified / created")

def upsert_user(*, github_id: int, login: str, email: str | None, name: str, avatar_url: str) -> dict:
    with Session(_engine) as session:
        user = session.exec(select(User).where(User.github_id == github_id)).first()
        now = _now()
        if user:
            user.login = login
            user.email = email
            user.name = name
            user.avatar_url = avatar_url
            user.last_login = now
        else:
            user = User(
                github_id=github_id, login=login, email=email, name=name,
                avatar_url=avatar_url, created_at=now, last_login=now,
            )
            session.add(user)
        session.commit()
        session.refresh(user)
        return _user_dict(user)

def get_user_by_id(user_id: int) -> dict | None:
    with Session(_engine) as session:
        user = session.get(User, user_id)
        return _user_dict(user) if user else None

def _user_dict(user: User) -> dict:
    return {
        "id": user.id, "github_id": user.github_id, "login": user.login,
        "email": user.email, "name": user.name, "avatar_url": user.avatar_url,
        "created_at": user.created_at, "last_login": user.last_login,
    }

def save_conversation(
    conversation_id: str, query: str, answer: str, source: str, user_id: int,
    *, searches: list[str] | None = None, seconds: float | None = None,
    sources: list[dict] | None = None, held: list[str] | None = None,
) -> None:
    with Session(_engine) as session:
        msg = ConversationMessage(
            conversation_id=conversation_id, query=query, answer=answer,
            source=source, user_id=user_id, timestamp=_now(),
            searches=json.dumps(searches or []), seconds=seconds,
            sources=json.dumps(sources or []), held=json.dumps(held or []),
        )
        session.add(msg)
        session.commit()

def get_conversations(user_id: int, limit: int = 10) -> list[dict]:
    """A user's conversations, most recently active first."""
    sql = text("""
        SELECT
            c.conversation_id,
            (SELECT query FROM conversations
              WHERE conversation_id = c.conversation_id AND user_id = :uid
              ORDER BY timestamp, id LIMIT 1) AS first_query,
            MAX(c.timestamp) AS last_updated
        FROM conversations c
        WHERE c.user_id = :uid
        GROUP BY c.conversation_id
        ORDER BY last_updated DESC, MAX(c.id) DESC
        LIMIT :limit
    """)
    with _engine.connect() as conn:
        rows = conn.execute(sql, {"uid": user_id, "limit": limit}).mappings().all()
    return [dict(row) for row in rows]

def _owned(conversation_id: str, user_id: int) -> tuple:
    return (ConversationMessage.conversation_id == conversation_id, ConversationMessage.user_id == user_id)

def get_messages_by_conversation(conversation_id: str, user_id: int, last: int | None = None) -> list[dict]:
    """Messages oldest first; *last* limits the result to the newest N."""
    # Timestamps only have 1-second resolution; the row id breaks ties.
    stmt = (
        select(ConversationMessage)
        .where(*_owned(conversation_id, user_id))
        .order_by(ConversationMessage.timestamp.desc(), ConversationMessage.id.desc())
        .limit(last)
    )
    with Session(_engine) as session:
        messages = session.exec(stmt).all()
    return [
        {
            "query": m.query, "answer": m.answer, "source": m.source, "timestamp": m.timestamp,
            "searches": json.loads(m.searches) if m.searches else [],
            "seconds": m.seconds,
            "sources": json.loads(m.sources) if m.sources else [],
            "held": json.loads(m.held) if m.held else [],
        }
        for m in reversed(messages)
    ]

def get_sent_searches(user_id: int) -> tuple[list[dict], dict[str, int]]:
    """Everything a user's saved questions sent out, oldest first, and how many
    questions had each kind of private detail kept back."""
    stmt = (
        select(ConversationMessage.searches, ConversationMessage.held, ConversationMessage.timestamp)
        .where(ConversationMessage.user_id == user_id)
        .order_by(ConversationMessage.timestamp, ConversationMessage.id)
    )
    with Session(_engine) as session:
        rows = session.exec(stmt).all()
    sent = [{"query": q, "timestamp": at} for searches, _, at in rows for q in json.loads(searches or "[]")]
    held = Counter(kind for _, kinds, _ in rows for kind in json.loads(kinds or "[]"))
    return sent, dict(held.most_common())

def delete_conversation(conversation_id: str, user_id: int) -> bool:
    with Session(_engine) as session:
        result = session.exec(delete(ConversationMessage).where(*_owned(conversation_id, user_id)))
        session.commit()
    return result.rowcount > 0
