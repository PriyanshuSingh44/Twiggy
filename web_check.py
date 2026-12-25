import sys
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

sys.path.insert(0, "web")
at = AppTest.from_file("web/streamlit_app.py", default_timeout=25).run()


def button(name):
    next(b for b in at.button if b.label == name).click().run()
    assert not at.exception, at.exception


at.text_input(key="eTrue").set_value(uuid.uuid4().hex + "@example.org")
at.text_input(key="pTrue").set_value(uuid.uuid4().hex)
next(t for t in at.text_input if t.label == "Delivery address").set_value("Test street")
button("Create account")
print([e.value for e in at.error], [b.label for b in at.button])
assert not at.error, at.error


def submit(text, voice=False):
    # Simulate a browser final transcript, including a rerun with the same event.
    event = SimpleNamespace(submitted=dict(text=text, voice=voice, id=uuid.uuid4().hex))
    with patch("voice._composer", return_value=event):
        at.run()
    assert not at.exception and not at.error


submit("order a reasmali fo rme", voice=True)
menu = at.session_state["messages"][-1]
assert "Which restaurant" in menu["text"], menu["text"]
assert len({d["restaurant"] for d in menu["dishes"]}) == len(menu["dishes"]) >= 2
assert all(d["name"].startswith("Rasmalai") for d in menu["dishes"])
assert not at.session_state["cart_snapshot"]["items"]
choice = menu["dishes"][1]
submit("from " + choice["restaurant"], voice=True)
assert at.session_state["cart_snapshot"]["items"][0]["id"] == choice["id"]
assert not at.session_state.get("pending")
assert at.button(key="decrease_" + choice["id"]).disabled
submit("review my order")
assert at.session_state["pending"] == "preview"
at.button(key="increase_" + choice["id"]).click().run()
assert not at.session_state.get("pending")
assert at.session_state["cart_snapshot"]["items"][0]["quantity"] == 2
assert at.session_state["cart_snapshot"]["total"] == 2 * choice["price"]
assert str(2 * choice["price"]) in at.button(key="review_basket_main").label
at.button(key="decrease_" + choice["id"]).click().run()
assert at.session_state["cart_snapshot"]["total"] == choice["price"]
assert at.button(key="decrease_" + choice["id"]).disabled
at.button(key=choice["id"]).click().run()
submit("I want dosa", voice=True)
assert not at.session_state["cart_snapshot"]["items"]
choices = at.session_state["messages"][-1]["dishes"]
submit("Please add the second one", voice=True)
assert at.session_state["cart_snapshot"]["items"][0]["id"] == choices[1]["id"]
assert at.session_state["cart_snapshot"]["items"][0]["quantity"] == 1
assert at.session_state["messages"][-1]["dishes"] == choices
submit("review my order", voice=True)
assert at.session_state["pending"] in ("preview", "approval")
at.button(key=choices[1]["id"]).click().run()
submit("something sweet")
assert not at.exception and not at.error
assert not any(b.label.startswith("Option ") for b in at.button)
chosen = at.session_state["messages"][-1]["dishes"][1]
at.button(key="add_" + chosen["id"]).click().run()
assert not at.exception and not at.error
assert not at.session_state.get("pending")
assert any(item["id"] == chosen["id"] for item in at.session_state["cart_snapshot"]["items"])
assert len([b for b in at.button if b.label.startswith("Add to basket")]) == 5
submit("spicy")
assert not at.exception and not at.error
matches = at.session_state["messages"][-1]["search"]["matches"]
assert len(matches) >= 5 and all(d["spice_level"] >= 3 for d in matches)
assert [d["rating"] for d in matches] == sorted((d["rating"] for d in matches), reverse=True)
second = next(d for d in matches[:5] if d["restaurant"] != chosen["restaurant"])
at.button(key="add_" + second["id"]).click().run()
assert at.session_state["cart_snapshot"]["total"] == chosen["price"] + second["price"]
assert not at.session_state.get("pending")
at.button(key=second["id"]).click().run()
at.button(key=chosen["id"]).click().run()
button("New chat · keep basket")
submit("Order spicy veg under ₹300 in 30 minutes, no peanuts")
assert not at.exception and not at.error
assert not at.session_state.get("pending")
assert at.session_state["cart_snapshot"]["items"]
submit("yes but make it two")
assert not at.session_state.get("pending")
assert at.session_state["cart_snapshot"]["items"][0]["quantity"] == 2
button("Review and place order")
assert at.session_state["pending"] == "approval"
button("Approve")
assert at.session_state["pending"] == "preview"
print([t.value for t in at.text])
submit("confirm the order", voice=True)
assert not at.exception and not at.error
assert at.session_state["oid"]
print("Streamlit order OK")
