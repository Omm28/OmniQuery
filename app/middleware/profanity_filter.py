"""
Word-list profanity check for user queries.

Called from the /ask route after authentication, so anonymous callers get a
401 like any other request and blocked replies carry a conversation_id.
"""
import re

from app.middleware.wordlist import BANNED_WORDS

MODERATION_REPLY = "Hey, let\u2019s keep it clean \U0001F605 Try rephrasing your question."


def contains_profanity(text: str) -> bool:
    words = re.split(r"\W+", text.lower())
    return any(w in BANNED_WORDS for w in words)
