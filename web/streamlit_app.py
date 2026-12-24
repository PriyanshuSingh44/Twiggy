import re

import httpx
import streamlit as st
from api_client import api, chat

st.set_page_config(page_title="Twiggy Genie · Food delivery", page_icon="🍊", layout="centered")
s = st.session_state
st.markdown(
    """<style>
.block-container{max-width:820px;padding-top:3rem}
h1,h2,h3{font-family:Georgia,serif!important;letter-spacing:-.035em!important;font-weight:500!important}
.brand{font:bold 22px Georgia;color:#ac3a16;letter-spacing:-1px;margin:0 0 24px}
.eyebrow{font:700 11px sans-serif;letter-spacing:2px;color:#a54120}
.hero{background:#1d4235;color:#fff9ee;padding:30px;border-radius:24px;position:relative;overflow:hidden;margin-bottom:22px}
.hero b{font:normal clamp(32px,5vw,50px)/1.04 Georgia;letter-spacing:-1.6px;display:block;margin:10px 0 16px}
.hero small{color:#fbd09b;font-size:11px;letter-spacing:2px;font-weight:700}
.hero svg{position:absolute;right:-30px;top:-15px;width:38%;transform:rotate(-15deg)}
.hero div{width:66%;font-size:14px;position:relative}
[data-testid=stChatMessage]{border-radius:18px}
@media(max-width:540px){.hero{padding:21px}.hero svg{right:-15px;top:5px}.hero div{width:78%}}
</style>""",
    unsafe_allow_html=True,
)
brand = '<div class="brand">✳ &nbsp;twiggy genie</div>'


def hero():
    st.markdown(
        """<section class="hero"><svg viewBox="0 0 260 260" xmlns="http://www.w3.org/2000/svg">
    <circle cx="130" cy="130" r="124" fill="#f6be65"/><circle cx="130" cy="130" r="111" stroke="#fffcdf" stroke-width="5" fill="#e98038"/>
    <circle cx="130" cy="130" r="96" fill="#fff3d3"/>
    <g fill="#cf4e27" stroke="#ad361d" stroke-width="3"><circle cx="84" cy="138" r="32"/><circle cx="145" cy="89" r="36"/><circle cx="158" cy="164" r="41"/></g>
    <path fill="#589251" d="M98 116Q32 99 65 67Q108 57 98 116M103 110Q84 51 123 44Q142 84 103 110M147 151Q182 92 217 118Q201 160 147 151M115 174Q113 215 82 203Q69 174 115 174"/>
    <g fill="#ffda89"><rect x="127" y="74" width="28" height="30" rx="6"/><rect x="70" y="124" width="28" height="26" rx="6"/><rect x="146" y="154" width="31" height="29" rx="6"/></g>
    <path d="M68 161Q100 118 163 135T189 178M121 54Q194 91 177 118" fill="none" stroke="#ffedc2" stroke-width="5" stroke-linecap="round"/></svg>
    <div><small>TWIGGY &nbsp; / &nbsp; GENIE</small><b>What are you<br>craving?</b>Tell me your budget, spice level or favourite dish. You'll review every order.</div></section>""",
        unsafe_allow_html=True,
    )


cities = ["Bengaluru", "Mumbai", "Delhi", "Chennai", "Pune", "Hyderabad"]
diets = ["veg", "jain", "eggetarian", "nonveg"]


def fields(p):
    city = st.selectbox("City", cities, index=cities.index(p.get("city", cities[0])))
    address = st.text_input(
        "Delivery address", p.get("address", ""), placeholder="Flat, building and street"
    )
    a, b = st.columns(2)
    diet = a.selectbox("Diet", diets, index=diets.index(p.get("diet", "veg")))
    default_budget = p.get("default_budget")
    budget = b.number_input(
        "Budget · ₹", 0, 100000, 500 if default_budget is None else default_budget
    )
    allergens = st.multiselect(
        "Allergies",
        ["peanut", "tree_nut", "egg", "shellfish", "gluten", "soy", "dairy"],
        p.get("allergens", []),
        accept_new_options=True,
    )
    return dict(
        city=city, address=address.strip(), diet=diet, default_budget=budget, allergens=allergens
    )


if "token" not in s:
    st.markdown(brand, unsafe_allow_html=True)
    hero()
    login, signup = st.tabs(["Sign in", "Create account"])
    submission = None
    for tab, new in [(login, False), (signup, True)]:
        with tab, st.form("new" if new else "return"):
            email = st.text_input("Email", key=f"e{new}")
            password = st.text_input(
                "Password",
                type="password",
                key=f"p{new}",
                placeholder="8 to 128 characters" if new else None,
            )
            body: dict[str, object] = dict(email=email.strip(), password=password)
            if new:
                body["profile"] = fields({})
            if st.form_submit_button(
                "Create account" if new else "Sign in", type="primary", width="stretch"
            ):
                submission = tab, "auth/signup" if new else "auth/login", body
    # Render both forms before api() can stop the run on an error.
    if submission:
        target, path, payload = submission
        with target:
            s.token = api(path, payload)["token"]
            st.rerun()
    st.caption("Simulated delivery · No payments or real orders")
    st.stop()
profile = api("profile")
with st.sidebar:
    st.markdown(brand, unsafe_allow_html=True)
    page = st.radio(
        "Navigate", ["Chat", "Orders", "Profile"], horizontal=True, label_visibility="collapsed"
    )
    st.divider()
    st.markdown('<div class="eyebrow">DELIVERING TO</div>', unsafe_allow_html=True)
    st.write(profile["address"], "·", profile["city"])
    st.caption(
        profile["diet"].title()
        + "  /  "
        + (", ".join(profile["allergens"]) or "No allergies listed")
    )

    @st.fragment(run_every=6)
    def cart():
        r = api("cart")
        st.subheader("Your basket")
        for d in r["items"]:
            st.write(f"{d['quantity']} × {d['name']}  ·  ₹{d['quantity'] * d['price']}")
            if st.button("Remove", key=d["id"]):
                api("add_to_cart", dict(mode="set", quantity=0, dish_id=d["id"]))
                s.pop("pending", None)
                st.rerun()
        if not r["items"]:
            st.caption("Your picks will appear here.")
        else:
            if r["warnings"]:
                st.warning(", ".join(r["warnings"]))
            st.write(f"**Total  ·  ₹{r['total']}**")
            if page == "Chat" and st.button("Review basket", width="stretch"):
                s.send = "preview"
                st.rerun()

    cart()
    st.divider()
    if st.button("Sign out"):
        s.clear()
        st.rerun()
    st.caption("Simulation only · No charges")


@st.fragment(run_every=5)
def tracking(oid):
    r = api("orders/" + oid)
    st.info(f"{r['status'].replace('_', ' ').title()}  ·  {r['eta_minutes']} min remaining")


if page == "Orders":
    st.title("Your orders")
    orders = api("orders")
    if not orders:
        st.write("No orders yet.")
    for o in orders:
        with st.container(border=True):
            st.write(" · ".join(f"{d['quantity']} × {d['name']}" for d in o["items"]))
            st.caption(f"₹{o['total']} · {o['id']}")
            tracking(o["id"])
            if st.checkbox("I want to cancel this order", key=o["id"]) and st.button(
                "Confirm cancellation", key="cancel" + o["id"]
            ):
                result = api("cancel_order", dict(order_id=o["id"]))
                if result.get("code"):
                    st.error(result["message"])
                else:
                    st.rerun()
    st.stop()
if page == "Profile":
    st.title("Food preferences")
    with st.form("edit"):
        changes = fields(profile)
        if st.form_submit_button("Save changes", type="primary"):
            api("profile", changes, "PUT")
            st.rerun()
    if st.button("Generate MCP token"):
        st.code(api("tokens", {})["token"])
        st.caption("Private bearer token · valid for 30 days")
    st.stop()
s.setdefault("messages", [])
typed = None
if not s.messages:
    st.markdown(brand, unsafe_allow_html=True)
    st.title("What are you craving?")
    st.write(
        "Tell me what you’d like in English or Hinglish. I’ll check menus and show you the total before you order."
    )
    with st.container():
        typed = st.chat_input(
            "Type a dish, budget or delivery time…",
            key="first_request",
            max_chars=600,
            submit_mode="disable",
            height=110,
        )
    budget_text = (
        f" · ₹{profile['default_budget']} budget" if profile["default_budget"] is not None else ""
    )
    st.caption(
        f"{profile['city']} · {profile['diet'].title()}{budget_text} · "
        + (
            "Avoiding " + ", ".join(profile["allergens"])
            if profile["allergens"]
            else "No allergies listed"
        )
    )
    with st.expander("Try an example"):
        for prompt in [
            "Spicy veg under ₹300 in 30 minutes",
            "Show me mild food",
            "Mujhe dosa dikhao, bina moongfali",
            "Order my usual",
        ]:
            if st.button(prompt, width="stretch"):
                s.send = prompt
else:
    if st.button("New chat · keep basket"):
        for k in ["messages", "sid", "pending", "oid"]:
            s.pop(k, None)
        st.rerun()


def trace(events):
    if events:
        with st.expander(
            f"{len(events)} tool call{'s' if len(events) != 1 else ''}", type="compact"
        ):
            for e in events:
                st.write(
                    f"**{e['tool'].replace('_', ' ').capitalize()}** · {e['summary']} · {e['ms']} ms"
                )
                st.json(e["args"], expanded=False)


def retry_last_message():
    s["retry_last_message"] = True


def dish_menu(dishes):
    fastest = min(d["eta_minutes"] for d in dishes)
    cheapest = min(d["price"] for d in dishes)
    chosen = None
    with st.container(gap="xsmall"):
        for dish in dishes:
            price = dish["price"]
            qty = dish["quantity"]
            minutes = dish["eta_minutes"]
            name = re.sub(r"([^\w\s])", r"\\\1", dish["name"])
            restaurant = re.sub(r"([^\w\s])", r"\\\1", dish["restaurant"])
            diet = {"veg": "Veg", "nonveg": "Non-veg", "egg": "Egg"}.get(dish["veg_type"], "")
            spice = dish["spice_level"]
            tag = ""
            if len(dishes) > 1:
                if price == cheapest and any(d["price"] > price for d in dishes):
                    tag = " :green-badge[Lowest price]"
                elif minutes == fastest and any(d["eta_minutes"] > minutes for d in dishes):
                    tag = " :blue-badge[Fastest]"
            with st.container(border=True, horizontal=True, vertical_alignment="center"):
                with st.container(gap=None):
                    st.markdown(f"**{name}**{tag}")
                    st.caption(
                        f"{restaurant}  ·  {diet}" + (f"  ·  Spice {spice}/5" if spice else "")
                    )
                    st.markdown(f":orange[:material/star:] {dish['rating']}  ·  {minutes} min")
                label = "Add" if qty == 1 else f"Add {qty}"
                if st.button(
                    f"{label} · ₹{price * qty}",
                    key=f"add_{dish['id']}",
                    icon=":material/add:",
                    help=f"Add {name} from {restaurant} to your basket for review",
                ):
                    chosen = dish
    return chosen


chosen_dish = None
retrying = s.pop("retry_last_message", False)
if retrying and s.messages:
    s.messages[-1].pop("failed", None)
for msg in s.messages:
    with st.chat_message(msg["role"]):
        trace(msg.get("events"))
        st.text(msg["text"])
    if msg is s.messages[-1] and msg.get("failed"):
        with st.chat_message("assistant"):
            st.error(
                "The connection dropped before Genie finished. "
                "Check Orders before retrying if this could have placed or cancelled an order."
            )
            st.button(
                "Retry message",
                key="retry_chat_message",
                icon=":material/refresh:",
                on_click=retry_last_message,
            )
    if msg is s.messages[-1] and msg.get("dishes"):
        chosen_dish = dish_menu(msg["dishes"])
if s.get("oid"):
    tracking(s.oid)
if s.get("pending"):
    with st.container(border=True):
        st.markdown("**Review order**" if s.pending == "preview" else "**Approval needed**")
        a, b = st.columns(2)
        label = "Confirm" if s.pending == "preview" else "Approve"
        if a.button(label, type="primary", width="stretch"):
            s.send = "yes"
        if b.button("Change", width="stretch"):
            s.send = "change"
if s.messages:
    placeholder = (
        "Type a dish name or change your preferences…"
        if s.messages[-1].get("dishes")
        else "Message Genie…"
    )
    typed = st.chat_input(placeholder, max_chars=600, submit_mode="disable")
text = s.messages[-1]["text"] if retrying else (typed or s.pop("send", "")).strip()
selected_id = s.messages[-1].get("dish_id") if retrying else None
if chosen_dish:
    text = f"Add {chosen_dish['name']} from {chosen_dish['restaurant']}"
    selected_id = chosen_dish["id"]
if text:
    s.pop("pending", None)
    if not retrying:
        s.messages.append(dict(role="user", text=text, dish_id=selected_id))
    st.chat_message("user").text(text)
    events: list[dict] = []
    received_done: list[bool] = []
    progress_labels = {
        "search_restaurants": "Searching nearby menus…",
        "get_menu": "Checking dish details…",
        "add_to_cart": "Updating your basket…",
        "view_cart": "Checking your basket…",
        "preview_order": "Reviewing your order…",
        "place_order": "Placing your order…",
        "track_order": "Checking order status…",
        "cancel_order": "Cancelling your order…",
    }

    def stream():
        for e in chat(text, selected_id):
            if "tool" in e:
                events.append(e)
                progress.update(
                    label=f":shimmer[{progress_labels.get(e['tool'], 'Working on your request…')}]"
                )
            elif "delta" in e:
                yield e["delta"]
            elif "done" in e:
                received_done.append(True)
                s.sid = e["session_id"]
                answer = e["done"]
                s.messages.append(
                    dict(
                        role="assistant",
                        text=answer.get("intro", answer["text"]),
                        events=events,
                        dishes=answer.get("dishes"),
                    )
                )
                if answer["kind"] in ("approval", "preview"):
                    s.pending = answer["kind"]
                if answer.get("order_id"):
                    s.oid = answer["order_id"]

    with st.chat_message("assistant"):
        progress = st.status(":shimmer[Finding the right options…]", type="compact")
        try:
            st.write_stream(stream(), cursor="▍")
        except httpx.HTTPError:
            s.messages[-1]["failed"] = True
            progress.update(label="Connection lost", state="error")
            st.rerun()
        if not received_done:
            s.messages[-1]["failed"] = True
            progress.update(label="The response ended early", state="error")
            st.rerun()
        progress.update(label="Genie replied", state="complete")
    st.rerun()
