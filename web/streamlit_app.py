import re

import httpx
import streamlit as st
from api_client import api, chat
from browser_session import forget_session, sync_session
from voice import composer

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


sync_session()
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
        s.cart_snapshot = r
        st.subheader("Your basket")
        for d in r["items"]:
            dish_id, qty = d["id"], d["quantity"]
            st.text(f"{d['name']}  ·  ₹{qty * d['price']}")
            with st.container(horizontal=True, vertical_alignment="center", gap="xsmall"):
                less = st.button(
                    "−",
                    key=f"decrease_{dish_id}",
                    disabled=qty <= 1,
                    help=f"Decrease quantity of {d['name']}",
                )
                st.markdown(f"**{qty}**", width="content")
                more = st.button(
                    "+",
                    key=f"increase_{dish_id}",
                    disabled=qty >= 100,
                    help=f"Increase quantity of {d['name']}",
                )
                remove = st.button("Remove", key=dish_id, type="tertiary")
            if less or more or remove:
                quantity = 0 if remove else qty + (1 if more else -1)
                result = api("add_to_cart", dict(mode="set", quantity=quantity, dish_id=dish_id))
                if result.get("code"):
                    st.warning(result["message"])
                    continue
                s.pop("pending", None)
                st.rerun()
        if not r["items"]:
            st.caption("Your picks will appear here.")
        else:
            if r["warnings"]:
                st.warning(", ".join(r["warnings"]))
            st.write(f"**Total  ·  ₹{r['total']}**")
            st.caption("Nothing is placed until you confirm.")
            if page == "Chat" and st.button("Review and place order", width="stretch"):
                s.send = "preview"
                st.rerun()

    cart()
    st.divider()
    if st.button("Sign out"):
        forget_session()
        st.rerun()
    st.caption("Simulation only · No charges")


@st.fragment(run_every=5)
def tracking(oid):
    r = api("orders/" + oid)
    st.info(f"{r['status'].replace('_', ' ').title()}  ·  {r['eta_minutes']} min remaining")


if page == "Chat" and (notice := s.pop("cart_notice", None)):
    st.success(notice)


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
typed, by_voice = "", False
if not s.messages:
    st.markdown(brand, unsafe_allow_html=True)
    st.title("What are you craving?")
    st.write(
        "Tell me what you’d like in English or Hinglish. I’ll check menus and show you the total before you order."
    )
    typed, by_voice = composer("Type or say what you’re craving…")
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


def trace(events, planner=None):
    if events:
        with st.expander(
            f"{len(events)} tool call{'s' if len(events) != 1 else ''}", type="compact"
        ):
            if planner:
                st.caption(planner)
            for e in events:
                st.write(
                    f"**{e['tool'].replace('_', ' ').capitalize()}** · {e['summary']} · {e['ms']} ms"
                )
                st.json(e["args"], expanded=False)


def retry_last_message():
    s["retry_last_message"] = True


def add_to_basket(dishes, search):
    dish = dishes[0]
    result = api(
        "add_to_cart",
        dict(
            dish_id=dish["id"],
            quantity=dish["quantity"],
            combine_restaurants=True,
            additional_ids=[item["id"] for item in dishes[1:]],
            diet=search.get("diet", "nonveg"),
            exclude_allergens=search.get("allergens", []),
        ),
    )
    if result.get("code"):
        st.warning(
            result["message"] + (" " + result["suggestion"] if result.get("suggestion") else "")
        )
        return
    s.pop("pending", None)
    count = sum(item["quantity"] for item in dishes)
    s.cart_notice = (
        f"Added {count} × {dish['name']} to your basket."
        if len(dishes) == 1
        else f"Added {count} items to your basket."
    )
    st.rerun()


def open_browse_dialog(search):
    for dish in search["matches"]:
        s.pop(f"browse_select_{dish['id']}", None)
    s["browse_search_query"] = ""
    browse_dialog(search)


@st.dialog("More dish options", width="large")
def browse_dialog(search):
    all_dishes = search["matches"]
    query = st.text_input(
        "Search dishes or restaurants",
        key="browse_search_query",
        live=True,
        placeholder="Type a dish or restaurant",
    )
    visible = [
        dish
        for dish in all_dishes
        if query.strip().casefold() in f"{dish['name']} {dish['restaurant']}".casefold()
    ]
    selected = [dish for dish in all_dishes if s.get(f"browse_select_{dish['id']}")]
    total = sum(dish["price"] * dish["quantity"] for dish in selected)
    st.caption(f"{len(visible)} options · {len(selected)} selected · ₹{total} to add")
    if not visible:
        st.info("No dishes match that search. Try another dish or restaurant name.")
    else:
        with st.container(height=310, border=True):
            for dish in visible:
                escaped_name = re.sub(r"([^\w\s])", r"\\\1", dish["name"])
                escaped_restaurant = re.sub(r"([^\w\s])", r"\\\1", dish["restaurant"])
                with st.container(border=True):
                    st.checkbox(
                        f"{dish['quantity']} × {escaped_name} · {escaped_restaurant}",
                        key=f"browse_select_{dish['id']}",
                        persist_state="session",
                    )
                    st.caption(
                        f"₹{dish['price']} · {dish['eta_minutes']} min · "
                        f"{dish['rating']}/5 · spice {dish['spice_level']}/5"
                    )
    if st.button(
        f"Confirm selection · add to basket · ₹{total}",
        type="primary",
        width="stretch",
        key="confirm_browse_selection",
        disabled=not selected,
    ):
        add_to_basket(selected, search)


def dish_menu(dishes, search):
    fastest = min(d["eta_minutes"] for d in dishes)
    cheapest = min(d["price"] for d in dishes)
    sources = bool(search and search.get("restaurant_choices"))
    st.caption("Top pick at each restaurant" if sources else "Top picks for your request")
    with st.container(gap="xsmall"):
        for position, dish in enumerate(dishes[:5], 1):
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
                    title, detail = (restaurant, name) if sources else (name, restaurant)
                    st.markdown(f"**{position}. {title}**{tag}")
                    st.caption(f"{detail}  ·  {diet}" + (f"  ·  Spice {spice}/5" if spice else ""))
                    st.markdown(f":orange[:material/star:] {dish['rating']}  ·  {minutes} min")
                if st.button(
                    f"Add to basket · ₹{price * qty}",
                    key=f"add_{dish['id']}",
                    icon=":material/add:",
                    help=f"Add {name} from {restaurant} to your basket for review",
                ):
                    add_to_basket([dish], search or {})
    if search and search.get("matches") and search["result_count"] > len(dishes[:5]):
        st.button(
            "Show more options",
            key="show_more_options",
            icon=":material/search:",
            on_click=open_browse_dialog,
            args=(search,),
            width="stretch",
        )


retrying = s.pop("retry_last_message", False)
if retrying and s.messages:
    s.messages[-1].pop("failed", None)
for msg in s.messages:
    with st.chat_message(msg["role"]):
        trace(msg.get("events"), msg.get("planner"))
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
        dish_menu(msg["dishes"], msg.get("search"))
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
    basket = s.get("cart_snapshot", {})
    if basket.get("items") and not s.get("pending"):
        if st.button(
            f"Review and place order · ₹{basket['total']}",
            type="primary",
            icon=":material/shopping_bag:",
            width="stretch",
            key="review_basket_main",
        ):
            s.send = "preview"
    hint = "Message Genie…"
    if s.get("pending") == "preview":
        hint = "Confirm your order or ask for changes…"
    elif s.get("pending"):
        hint = "Say yes to approve or no to change…"
    elif s.messages[-1].get("dishes"):
        hint = "Say a dish name or ask for more…"
    with st.bottom:
        typed, by_voice = composer(hint, bool(s.get("send") or retrying))
text = s.messages[-1]["text"] if retrying else (typed or s.pop("send", "")).strip()
if retrying:
    by_voice = s.messages[-1].get("voice", False)
selected_id = s.messages[-1].get("dish_id") if retrying else None
if text:
    s.pop("pending", None)
    previous_search = s.messages[-1].pop("search", None) if s.messages else None
    if not retrying:
        s.messages.append(dict(role="user", text=text, dish_id=selected_id, voice=by_voice))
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
        planner = None
        for e in chat(text, selected_id, voice=by_voice):
            if "planner" in e:
                planner = e["planner"]
            elif "tool" in e:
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
                        planner=planner,
                        dishes=answer.get("dishes"),
                        search=previous_search
                        if answer["kind"] == "added" and answer.get("dishes")
                        else answer.get("search"),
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
