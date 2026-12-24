import sys
import uuid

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
at.chat_input[0].set_value("something sweet").run()
assert not at.exception and not at.error
assert not any(b.label.startswith("Option ") for b in at.button)
chosen = at.session_state["messages"][-1]["dishes"][1]
at.button(key="add_" + chosen["id"]).click().run()
assert not at.exception and not at.error
assert at.session_state["pending"] == "preview"
assert chosen["name"] in at.session_state["messages"][-1]["text"]
assert chosen["restaurant"] in at.session_state["messages"][-1]["text"]
assert not any(b.label.startswith("Add ·") for b in at.button)
at.chat_input[0].set_value("remove it").run()
button("New chat · keep basket")
at.chat_input[0].set_value("Order spicy veg under ₹300 in 30 minutes, no peanuts").run()
assert not at.exception and not at.error
assert at.session_state["pending"] == "preview"
at.chat_input[0].set_value("yes but make it two").run()
assert at.session_state["pending"] == "approval"
button("Approve")
assert at.session_state["pending"] == "preview"
print([t.value for t in at.text])
button("Confirm")
assert at.session_state["oid"]
print("Streamlit order OK")
