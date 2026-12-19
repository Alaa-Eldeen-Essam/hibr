"""The daily release check: newer releases are reported, it is cached for a day, and it can be switched off."""
import pytest

from hibr import updates


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.delenv("HIBR_NO_UPDATE_CHECK", raising=False)
    return tmp_path


def test_newer_release_is_reported_and_cached(home, monkeypatch):
    calls = []
    monkeypatch.setattr(updates, "__version__", "0.4.4")
    monkeypatch.setattr(updates, "_latest", lambda: calls.append(1) or {"version": "0.5.0", "url": "https://x/v0.5.0"})
    r = updates.check()
    assert r["newer"] and r["latest"] == "0.5.0" and r["url"] == "https://x/v0.5.0"
    updates.check()
    assert len(calls) == 1  # asked once a day at most
    updates.check(force=True)
    assert len(calls) == 2


def test_same_or_older_is_not_newer(home, monkeypatch):
    monkeypatch.setattr(updates, "__version__", "0.4.10")
    monkeypatch.setattr(updates, "_latest", lambda: {"version": "0.4.9", "url": "u"})
    assert updates.check()["newer"] is False  # 0.4.10 > 0.4.9: numbers, not text


def test_switched_off_asks_nothing(home, monkeypatch):
    from hibr import config

    monkeypatch.setattr(updates, "_latest", lambda: pytest.fail("must not ask GitHub"))
    config.set_setting("update_check", False)
    assert updates.check()["enabled"] is False
    config.set_setting("update_check", None)
    monkeypatch.setenv("HIBR_NO_UPDATE_CHECK", "1")
    assert updates.check()["enabled"] is False


def test_offline_is_silent(home, monkeypatch):
    def fail():
        raise OSError("offline")

    monkeypatch.setattr(updates, "_latest", fail)
    r = updates.check()
    assert r["enabled"] and r["newer"] is False and r["latest"] is None
