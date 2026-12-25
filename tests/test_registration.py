import importlib
from pathlib import Path
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest


def test_registration_after_failed_login(client, monkeypatch):
    web = Path(__file__).resolve().parents[1] / "web"
    monkeypatch.syspath_prepend(str(web))

    monkeypatch.setattr(importlib.import_module("api_client"), "connection", lambda: client)
    app = AppTest.from_file(str(web / "streamlit_app.py"), default_timeout=15).run()
    email = "signup-flow@example.org"
    password = "local-test-only"
    app.text_input(key="eFalse").set_value(email)
    app.text_input(key="pFalse").set_value(password)
    app.button[0].click().run()
    assert not app.exception
    assert app.error[0].value == "Invalid credentials"
    assert app.button[1].label == "Create account"

    app.text_input(key="eTrue").set_value(email)
    app.text_input(key="pTrue").set_value(password)
    app.button[1].click().run()
    assert not app.exception
    assert "delivery address" in app.error[0].value
    assert "password" not in app.error[0].value
    next(t for t in app.text_input if t.label == "Delivery address").set_value("Test street")
    app.button[1].click().run()
    assert not app.exception and not app.error
    assert app.session_state["token"]
    next(b for b in app.button if b.label == "Sign out").click().run()
    assert "token" not in app.session_state
    app.text_input(key="eFalse").set_value(email)
    app.text_input(key="pFalse").set_value(password)
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert app.session_state["token"]


def test_refresh_resumes_only_a_valid_tab_and_logout_invalidates_it(client, monkeypatch):
    web = Path(__file__).resolve().parents[1] / "web"
    monkeypatch.syspath_prepend(str(web))
    monkeypatch.setattr(importlib.import_module("api_client"), "connection", lambda: client)
    storage = importlib.import_module("browser_session")
    token = client.post(
        "/api/eval/token", json=dict(city="Bengaluru", diet="veg", allergens=[], budget=500)
    ).json()["token"]

    def tab():
        return AppTest.from_file(str(web / "streamlit_app.py"), default_timeout=15)

    first = tab()
    first.session_state["token"] = token
    first.run()
    handle = first.session_state["tab_handle"]
    assert handle != token
    assert "token" not in tab().run().session_state
    monkeypatch.setattr(storage, "_storage", lambda **kwargs: SimpleNamespace(resume=handle))
    refreshed = tab().run()
    assert refreshed.session_state["token"] == token
    next(b for b in refreshed.button if b.label == "Sign out").click().run()
    assert "token" not in tab().run().session_state


def test_session_survives_idle_but_expires(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "web"))
    storage = importlib.import_module("browser_session")
    path = tmp_path / "sessions.db"
    monkeypatch.setenv("TWIGGY_SESSION_DB", str(path))
    token = "test-only-bearer"
    handle = storage._save(token)
    assert handle.encode() not in path.read_bytes()
    assert token.encode() not in path.read_bytes()
    assert storage._restore("invalid") is None
    now = storage.time.time()
    monkeypatch.setattr(storage.time, "time", lambda: now + 3600)
    assert storage._restore(handle) == token
    monkeypatch.setattr(storage.time, "time", lambda: now + 86401)
    assert storage._restore(handle) is None
