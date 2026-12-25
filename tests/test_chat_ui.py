import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from streamlit.testing.v1 import AppTest


def test_chat_stream_failure_can_retry_without_duplicating_prompt(client, monkeypatch):
    web = Path(__file__).resolve().parents[1] / "web"
    monkeypatch.syspath_prepend(str(web))
    api_client = importlib.import_module("api_client")

    monkeypatch.setattr(api_client, "connection", lambda: client)
    calls = []

    def chat(text, dish_id=None, *, voice=False):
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

    event = SimpleNamespace(submitted=dict(text="something sweet", voice=False, id="test"))
    with patch("voice._composer", return_value=event):
        app.run()
    assert not app.exception
    assert any("Check Orders before retrying" in error.value for error in app.error)

    app.button(key="retry_chat_message").click().run()
    assert not app.exception
    assert calls == [("something sweet", None), ("something sweet", None)]
    assert sum(message["role"] == "user" for message in app.session_state["messages"]) == 1
    assert any(text.value == "I found a dessert." for text in app.text)
    assert all(button.key != "retry_chat_message" for button in app.button)


def test_dish_menu_stays_open_and_browse_adds_multiple_dishes(monkeypatch):
    web = Path(__file__).resolve().parents[1] / "web"
    monkeypatch.syspath_prepend(str(web))
    api_client = importlib.import_module("api_client")
    profile = dict(
        city="Bengaluru",
        address="Test street",
        diet="veg",
        allergens=[],
        default_budget=1000,
    )
    dishes = [
        dict(
            id=f"D{i:04d}",
            name=f"Dessert {i}",
            restaurant_id="R001" if i <= 6 else "R002",
            restaurant="Sweet House" if i <= 6 else "Other Sweets",
            quantity=1,
            price=100 + i,
            eta_minutes=20,
            rating=4.0 + i / 10,
            spice_level=1,
            veg_type="veg",
        )
        for i in range(1, 9)
    ]
    catalog = {dish["id"]: dish for dish in dishes}
    basket = {"items": [], "total": 0, "restaurant_id": None, "warnings": []}
    add_calls = []

    def api(path, body=None, method=None):
        if path == "profile":
            return profile
        if path == "cart":
            return basket
        if path == "add_to_cart":
            assert body["combine_restaurants"]
            for item in [body["dish_id"], *body["additional_ids"]]:
                add_calls.append(item)
                basket["items"].append({**catalog[item], "quantity": body["quantity"]})
            basket["total"] = sum(item["price"] * item["quantity"] for item in basket["items"])
            return basket
        raise AssertionError(f"Unexpected API path: {path}")

    monkeypatch.setattr(api_client, "api", api)

    def chat(text, dish_id=None, *, voice=False):
        assert text == "something sweet"
        answer = dict(
            kind="choices",
            text="Choose a dessert.",
            intro="Choose a dessert.",
            dishes=dishes[:5],
            search=dict(
                query="",
                dish_query="",
                restaurant="",
                cuisine="desserts",
                max_price=None,
                max_eta=None,
                min_rating=None,
                spice=None,
                max_spice=None,
                quantity=1,
                sort="recommended",
                restaurant_id=None,
                result_count=8,
                matches=dishes,
            ),
        )
        yield {"done": answer, "session_id": "test-session"}

    monkeypatch.setattr(api_client, "chat", chat)
    app = AppTest.from_file(str(web / "streamlit_app.py"), default_timeout=15)
    app.session_state["token"] = "test-token"
    app.run()
    event = SimpleNamespace(submitted=dict(text="something sweet", voice=False, id="test"))
    with patch("voice._composer", return_value=event):
        app.run()
    assert not app.exception

    app.button(key="show_more_options").click().run()
    app.text_input(key="browse_search_query").set_value("Dessert 6").run()
    assert any(box.key == "browse_select_D0006" for box in app.checkbox)
    assert all(box.key != "browse_select_D0007" for box in app.checkbox)
    app.checkbox(key="browse_select_D0006").check().run()
    app.text_input(key="browse_search_query").set_value("Other Sweets").run()
    app.checkbox(key="browse_select_D0007").check().run()
    assert not add_calls
    assert not app.button(key="confirm_browse_selection").disabled
    app.button(key="confirm_browse_selection").click().run()
    assert not app.exception
    assert add_calls == ["D0006", "D0007"]

    app.button(key="add_D0001").click().run()
    assert not app.exception
    assert len([button for button in app.button if button.label.startswith("Add to basket")]) == 5
    assert any(button.key == "show_more_options" for button in app.button)

    app.button(key="show_more_options").click().run()
    assert not app.checkbox(key="browse_select_D0007").value
    app.checkbox(key="browse_select_D0002").check().run()
    app.checkbox(key="browse_select_D0003").check().run()
    app.button(key="confirm_browse_selection").click().run()
    assert not app.exception
    assert add_calls[:3] == ["D0006", "D0007", "D0001"]
    assert set(add_calls[3:]) == {"D0002", "D0003"}
    assert len(app.session_state["cart_snapshot"]["items"]) == 5
    assert app.session_state["cart_snapshot"]["total"] == sum(
        item["price"] for item in basket["items"]
    )
    assert not app.session_state.get("pending")
