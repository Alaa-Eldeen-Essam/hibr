import pytest


@pytest.fixture(autouse=True)
def _no_result_cache(monkeypatch):
    """Tests count engine calls: the result cache stays off unless a test turns it on (tests/test_cache.py)."""
    monkeypatch.setenv("HIBR_NO_CACHE", "1")
