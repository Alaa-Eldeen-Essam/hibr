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


def test_models_list_without_engine_packs(tmp_path, monkeypatch):
    """The desktop app ships without paddle and easyocr: their model files must still be listed (this crashed
    the whole list, so the app showed 0 models)."""
    import hibr.registry.catalog as cat

    monkeypatch.setenv("HIBR_HOME", str(tmp_path))
    monkeypatch.setattr(cat, "_has", lambda module, pack=None: False)
    rec = tmp_path / "paddle" / "official_models" / "arabic_PP-OCRv5_mobile_rec"
    rec.mkdir(parents=True)
    (rec / "inference.json").write_bytes(b"x" * 100)
    (tmp_path / "easyocr").mkdir()
    (tmp_path / "easyocr" / "arabic.pth").write_bytes(b"x" * 50)
    (tmp_path / "easyocr" / "craft_mlt_25k.pth").write_bytes(b"x" * 10)
    found = {p.name: p for p in cat.installed_packages()}
    assert found["paddle:ar"].disk_size() == 100 and found["easyocr:arabic"].disk_size() == 50
    assert "easyocr:craft_mlt_25k" not in found


def test_missing_engine_hint_fits_the_app_and_pip(monkeypatch):
    from hibr.errors import EngineNotInstalled
    monkeypatch.delenv("HIBR_BUNDLED", raising=False)
    assert "pip install hibr[paddle]" in str(EngineNotInstalled("paddle-vl"))
    monkeypatch.setenv("HIBR_BUNDLED", "1")
    assert "Models → Engine packs (surya)" in str(EngineNotInstalled("surya"))


def test_pull_plan_asks_for_the_pack_first_when_its_library_names_the_files(monkeypatch):
    from fastapi.testclient import TestClient

    from hibr import server
    from hibr.registry import catalog

    def resolve(name):
        raise ModuleNotFoundError("No module named 'paddleocr'")
    monkeypatch.setattr(catalog, "resolve", resolve)
    monkeypatch.setattr(server, "_missing_pack", lambda engine: "paddle" if engine.startswith("paddle") else None)
    plan = TestClient(server.app).get("/api/pull/plan", params={"name": "paddle:de"}).json()
    assert plan["pack"] == "paddle" and plan["pack_first"] is True and plan["files"] == []
