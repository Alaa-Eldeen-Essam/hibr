"""Engine packs: requirements come from Hibr's own extras; only the desktop app's Python installs them."""
import pytest
from fastapi.testclient import TestClient

from hibr import packs


def test_requirements_follow_the_extras():
    assert packs.requirements("paddle") == ["paddleocr>=3.0", "paddlepaddle>=3.0"]
    assert set(packs.requirements("rapidocr")) == {"rapidocr>=3.0", "onnxruntime>=1.17"}
    assert all(packs.requirements(p) for p in packs.PACKS)


def test_pip_installs_are_never_changed(tmp_path, monkeypatch):
    from hibr.server import app

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.delenv("HIBR_BUNDLED", raising=False)
    monkeypatch.setattr(packs, "plan", lambda pack: {"command": f'pip install "hibr[{pack}]"'})
    r = TestClient(app).post("/api/packs/install", json={"pack": "paddle"})
    assert r.status_code == 409 and 'pip install "hibr[paddle]"' in r.json()["detail"]
    with pytest.raises(PermissionError):
        list(packs.install("paddle"))


def test_status_and_unknown_pack(tmp_path, monkeypatch):
    from hibr.server import app

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    c = TestClient(app)
    body = c.get("/api/packs").json()
    assert {p["pack"] for p in body["packs"]} == set(packs.PACKS) and "bundled" in body
    assert c.get("/api/packs/plan", params={"pack": "nope"}).status_code == 404


def test_env_lives_in_the_models_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    assert packs.env_dir() == tmp_path / "env" and str(packs.env_python()).startswith(str(tmp_path))
