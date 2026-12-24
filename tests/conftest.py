"""
Shared test setup.

Env vars are set before any `app` import: auth config refuses to load without
them, and the database path must point at a throwaway file.
"""
import json
import os
import tempfile
from types import SimpleNamespace

_TMP_DIR = tempfile.mkdtemp(prefix="omniquery-tests-")
os.environ["OMNIQUERY_DB_PATH"] = os.path.join(_TMP_DIR, "test.db")
os.environ["GITHUB_CLIENT_ID"] = "test-client-id"
os.environ["GITHUB_CLIENT_SECRET"] = "test-client-secret"
os.environ["TAVILY_API_KEY"] = "test-key"  # tests never reach the network
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256"

import pytest

from app import border


class FakeOfficer:
    """Stands in for the local model's private-detail check: knows a few names."""

    NAMES = ("John Smith", "Jane Doe", "omkar")

    def invoke(self, messages):
        text = messages[-1].content
        return SimpleNamespace(content=json.dumps({"names": [n for n in self.NAMES if n in text]}))


@pytest.fixture(autouse=True)
def fake_officer(monkeypatch):
    monkeypatch.setattr(border, "_officer", FakeOfficer())
    border._by_model.cache_clear()
