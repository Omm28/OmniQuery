"""
Shared test setup.

Env vars are set before any `app` import: auth config refuses to load without
them, and the database path must point at a throwaway file.
"""
import os
import re
import tempfile
from types import SimpleNamespace

_TMP_DIR = tempfile.mkdtemp(prefix="omniquery-tests-")
os.environ["OMNIQUERY_DB_PATH"] = os.path.join(_TMP_DIR, "test.db")
os.environ.setdefault("GITHUB_CLIENT_ID", "test-client-id")
os.environ.setdefault("GITHUB_CLIENT_SECRET", "test-client-secret")
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256"

import pytest

from app import anonymizer


class FakeAnalyzer:
    """
    Stands in for Presidio's AnalyzerEngine (which needs a ~560MB spaCy model).
    Detects emails by regex and a fixed list of names as PERSON.
    """

    NAMES = ("John Smith", "Jane Doe")
    EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

    def analyze(self, text, language, entities, score_threshold):
        results = [
            SimpleNamespace(entity_type="EMAIL_ADDRESS", start=m.start(), end=m.end(), score=1.0)
            for m in self.EMAIL.finditer(text)
        ]
        for name in self.NAMES:
            for m in re.finditer(re.escape(name), text):
                results.append(
                    SimpleNamespace(entity_type="PERSON", start=m.start(), end=m.end(), score=0.85)
                )
        return results


@pytest.fixture(autouse=True)
def fake_analyzer(monkeypatch):
    monkeypatch.setattr(anonymizer, "_analyzer", FakeAnalyzer())
