import importlib
from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest


def test_chat_stream_failure_can_retry_without_duplicating_prompt(client, monkeypatch):
    web = Path(__file__).resolve().parents[1] / "web"
    monkeypatch.syspath_prepend(str(web))
    api_client = importlib.import_module("api_client")

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, httpx.URL(url).path, **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    calls = []

    def chat(text, dish_id=None):
        calls.append((text, dish_id))
        if len(calls) == 1:
            raise httpx.ReadTimeout("simulated stream timeout")
        yield {"delta": "I found a dessert."}
        yield {
            "done": {
                "intro": "I found a dessert.",
                "text": "I found a dessert.",
                "kind": "choices",
                "dishes": [],
            },
            "session_id": "test-session",
        }

    monkeypatch.setattr(api_client, "chat", chat)
    token = client.post(
        "/api/eval/token",
        json=dict(city="Bengaluru", diet="veg", allergens=[], budget=300),
    ).json()["token"]
    app = AppTest.from_file(str(web / "streamlit_app.py"), default_timeout=15)
    app.session_state["token"] = token
    app.run()

    app.chat_input[0].set_value("something sweet").run()
    assert not app.exception
    assert any("Check Orders before retrying" in error.value for error in app.error)

    app.button(key="retry_chat_message").click().run()
    assert not app.exception
    assert calls == [("something sweet", None), ("something sweet", None)]
    assert sum(message["role"] == "user" for message in app.session_state["messages"]) == 1
    assert any(text.value == "I found a dessert." for text in app.text)
    assert all(button.key != "retry_chat_message" for button in app.button)
