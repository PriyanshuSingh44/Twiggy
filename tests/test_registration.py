from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest


def test_registration_after_failed_login(client, monkeypatch):
    web = Path(__file__).resolve().parents[1] / "web"
    monkeypatch.syspath_prepend(str(web))

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, httpx.URL(url).path, **kwargs)

    monkeypatch.setattr(httpx, "request", request)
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
