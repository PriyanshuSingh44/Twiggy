import asyncio
import json
import re
import time
import weakref
from typing import TypedDict

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .. import db as m
from ..auth import current
from ..guardrails import tighten
from .client import connect
from .llm import Intent, understand
from .parser import parse, selection

router = APIRouter()
locks: weakref.WeakValueDictionary = weakref.WeakValueDictionary()


class Chat(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    session_id: str | None = None
    dish_id: str | None = Field(default=None, max_length=64)
    cards: bool = False


def reply(kind, text, **extra):
    return dict(kind=kind, text=text, **extra)


def describe(items):
    return ", ".join(f"{d['quantity']} × {d['name']} (₹{d['price']} each)" for d in items)


def recent_order(user):
    # Confirmation time breaks ties when the demo clock is frozen.
    with m.engine.connect() as db:
        return db.execute(
            m.orders.select()
            .join(m.checks, m.orders.c.confirmation_id == m.checks.c.id)
            .where(m.orders.c.user_id == user, m.orders.c.cancelled_at.is_(None))
            .order_by(m.checks.c.used_at.desc())
            .limit(1)
        ).first()


def choice_reply(choices, intro, kind="clarify"):
    dishes = choices["dishes"]
    lines = [
        f"{d['name']} · {d['restaurant']}\n₹{d['price']} each · {d['eta_minutes']} min "
        f"· {d['rating']}/5 · spice {d['spice_level']}/5"
        for d in dishes
    ]
    return reply(kind, "\n\n".join([intro, *lines]), intro=intro, dishes=dishes, count=len(dishes))


def offer(state, options, intent, alternatives):
    dishes = [
        dict(
            id=d["id"],
            name=d["name"],
            restaurant=r["name"],
            quantity=intent.quantity,
            price=d["price"],
            eta_minutes=d["eta_minutes"],
            rating=d["rating"],
            spice_level=d["spice_level"],
            veg_type=d["veg_type"],
        )
        for d, r in options[:5]
    ]
    state["choices"] = dict(dishes=dishes, intent=intent.model_dump())
    intro = (
        "I couldn't find an exact match. Would you like one of these instead?"
        if alternatives
        else "Which dish would you like? You can also type its name."
    )
    if intent.quantity > 1:
        intro += f" You asked for {intent.quantity} portions."
    return choice_reply(state["choices"], intro, "unavailable" if alternatives else "choices")


def named_choices(message, dishes):
    """Match only a dish reference, never drop modifiers like 'without dairy'."""
    phrase = re.sub(
        r"^(?:i(?:'ll| will) take|i want|add|order|choose|pick|get|go with) ", "", message
    )
    phrase = phrase.removeprefix("the ").removesuffix(" please").strip()
    matches = []
    for dish in dishes:
        name = dish["name"].lower()
        base = name.split(" (")[0]
        restaurant = dish["restaurant"].lower()
        if phrase in {name, base, f"{name} from {restaurant}", f"{base} from {restaurant}"}:
            matches.append(dish)
    return matches


class Turn(TypedDict, total=False):
    intent: object
    response: dict
    selected: str


async def converse(client, user, sid, state, text, emit, dish_id=None):
    count = 0

    async def tool(name, **args):
        nonlocal count
        count += 1
        if count > 8:
            raise RuntimeError("Turn limit")
        if name in ["search_restaurants", "preview_order", "add_to_cart"]:
            args.update(
                diet=state.get("diet", "nonveg"), exclude_allergens=state.get("allergens", [])
            )
        start = time.monotonic()
        res = await client.call_tool(name, args)
        if res.isError:
            raise ValueError(name)
        out = res.structuredContent
        summary = (
            out.get("code")
            or out.get("status")
            or (
                f"{len(out['restaurants'])} restaurants"
                if name == "search_restaurants"
                else f"₹{out.get('total')}"
            )
        )
        emit(
            dict(
                tool=name,
                args={k: v for k, v in args.items() if k != "confirmation_id"},
                summary=summary,
                ms=round(1000 * (time.monotonic() - start)),
            )
        )
        return out

    def failure(out):
        return reply("blocked", out["message"] + " " + out["suggestion"], code=out["code"])

    async def preview(flags=None):
        flags = flags or {}
        r = await tool("preview_order", max_total=state.get("budget"), **flags)
        if r.get("code") in ["BUDGET_EXCEEDED", "HIGH_VALUE_CONFIRMATION_REQUIRED"]:
            key = "allow_over_budget" if r["code"] == "BUDGET_EXCEEDED" else "confirm_high_value"
            state["pending"] = dict(action="override", flags={**flags, key: True}, items=r["items"])
            return reply(
                "approval",
                describe(r["items"]) + ". " + r["message"] + " Continue to review?",
                code=r["code"],
            )
        if r.get("code"):
            return failure(r)
        if state.get("max_eta") is not None and r["eta_minutes"] > state["max_eta"]:
            return reply(
                "unavailable",
                f"This basket takes {r['eta_minutes']} minutes, beyond your "
                f"{state['max_eta']}-minute limit. What would you like to change?",
            )
        state["pending"] = dict(action="place", cid=r["confirmation_id"])
        return reply(
            "preview",
            f"{describe(r['items'])}\n\n₹{r['total']} total · {r['eta_minutes']} min · {r['address']}\n\nConfirm this order?",
            total=r["total"],
        )

    async def plan(_):
        pending = state.pop("pending", None)
        message = text.strip().lower().rstrip("!.?")
        choices = state.get("choices")
        dishes = choices.get("dishes", []) if choices else []
        if dish_id is not None:
            if not any(d["id"] == dish_id for d in dishes):
                return {
                    "response": reply(
                        "clarify", "That menu has changed. What should I look for again?"
                    )
                }
            state.pop("choices")
            return {"intent": Intent(**choices["intent"]), "selected": dish_id}
        if message in ("no", "change", "nahi"):
            return {"response": reply("clarify", "What would you like to change?")}
        if text.strip().lower() in ("yes", "confirm", "haan"):
            if not pending:
                if dishes:
                    return {"response": choice_reply(choices, "Which dish would you like to add?")}
                return {"response": reply("clarify", "What would you like to order?")}
            if pending["action"] == "override":
                cart = await tool("view_cart")
                result = (
                    await preview(pending["flags"])
                    if cart["items"] == pending["items"]
                    else await preview()
                )
            else:
                cancel = pending["action"] == "cancel"
                r = (
                    await tool("cancel_order", order_id=pending["oid"])
                    if cancel
                    else await tool("place_order", confirmation_id=pending["cid"])
                )
                if r.get("code"):
                    result = failure(r)
                else:
                    state["order"] = r["order_id"]
                    state.pop("budget", None)
                    state.pop("max_eta", None)
                    result = reply(
                        "cancelled" if cancel else "placed",
                        f"Order {r['status'].lower()} · {r['order_id']}",
                        order_id=r["order_id"],
                    )
            return {"response": result}
        if message in {"hi", "hello", "hey", "help", "namaste", "what can you do"}:
            return {
                "response": reply(
                    "clarify",
                    "Hi! I can compare dishes, change your basket and track orders. "
                    "Try “show mild dinners under ₹350” or “order my usual”. What are you craving?",
                )
            }
        if re.fullmatch(
            r"(?:show |view |what's in |what is in |check )?(?:my |the )?(?:cart|basket)", message
        ):
            cart = await tool("view_cart")
            summary = (
                f"{describe(cart['items'])}\n\n₹{cart['total']} total. Type “preview” to review."
                if cart["items"]
                else "Your basket is empty. What would you like to try?"
            )
            return {"response": reply("cart", summary)}
        pick = selection(message)
        if dishes and pick is not None and not 1 <= pick <= len(dishes):
            return {"response": choice_reply(choices, "Which of these dishes did you mean?")}
        matches = (
            [dishes[pick - 1]] if dishes and pick is not None else named_choices(message, dishes)
        )
        if len(matches) > 1:
            choices["dishes"] = matches
            return {
                "response": choice_reply(choices, "I found a few matches. Which would you like?")
            }
        if matches:
            state.pop("choices")
            return {"intent": Intent(**choices["intent"]), "selected": matches[0]["id"]}
        if pick is not None:
            return {"response": reply("clarify", "Which dish should I look for?")}
        state.pop("choices", None)
        local = parse(text)
        repeat = message in {
            "my usual",
            "order my usual",
            "the usual",
            "repeat my last order",
            "reorder",
            "same as last time",
        }
        if repeat:
            last = recent_order(user)
            if not last:
                return {
                    "response": reply(
                        "clarify", "I don't see a previous order. What would you like to try?"
                    )
                }
            if len(last.items) != 1:
                return {
                    "response": reply(
                        "clarify",
                        "Your last order had several dishes. Which one should I find?\n"
                        + describe(last.items),
                    )
                }
            item = last.items[0]
            return {"intent": Intent(quantity=item["quantity"]), "selected": item["id"]}
        i = await understand(text, state, user, sid, local)
        for parsed in [local, i]:
            state.update(
                {
                    k: v
                    for k, v in tighten(
                        dict(
                            diet=state.get("diet", "nonveg"), allergens=state.get("allergens", [])
                        ),
                        dict(diet=parsed.diet, allergens=parsed.exclude_allergens),
                    ).items()
                }
            )
        state["last"] = text
        if i.max_total is not None:
            state["budget"] = i.max_total
        if i.max_eta is not None:
            state["max_eta"] = i.max_eta
        if (
            choices
            and not i.query
            and not i.restaurant
            and not i.cuisine
            and i.action in ("find", "show", "clarify")
            and (
                i.max_total is not None
                or i.max_eta
                or i.max_spice
                or i.spice
                or i.min_rating
                or i.sort != "recommended"
                or i.exclude_allergens
                or i.diet != "nonveg"
            )
        ):
            previous = Intent(**choices["intent"])
            for field in (
                "query",
                "restaurant",
                "cuisine",
                "spice",
                "max_spice",
                "min_rating",
                "quantity",
                "sort",
            ):
                if getattr(i, field) == Intent.model_fields[field].default:
                    setattr(i, field, getattr(previous, field))
            if local.max_spice:
                i.spice = None
            if local.spice:
                i.max_spice = None
            i.action = "show"
        if (
            pending
            and pending["action"] in ("place", "override")
            and i.action == "find"
            and not (i.query or i.restaurant or i.cuisine or i.spice or i.max_spice)
        ):
            # A constraint-only reply must never add a second, unrelated dish.
            i.action = "preview"
        return {"intent": i}

    async def act(i, selected):
        if i.action in ["cancel", "track"]:
            oid = state.get("order")
            if not oid and i.action == "track":
                last = recent_order(user)
                if last:
                    oid = last.id
            if not oid:
                return reply("clarify", "Which order? Open Orders to review previous purchases.")
            if i.action == "cancel":
                state["pending"] = dict(action="cancel", oid=oid)
                return reply("approval", f"Cancel order {oid}?")
            r = await tool("track_order", order_id=oid)
            return (
                failure(r)
                if r.get("code")
                else reply("status", f"{r['status']} · {r['eta_minutes']} min left")
            )
        if i.action == "clarify":
            return reply("clarify", "What dish or cuisine are you in the mood for?")
        if i.action == "preview":
            return await preview()
        cart = await tool("view_cart")
        old = cart["items"]
        edit = i.action in ["quantity", "remove", "swap"]
        target = old[-1] if old else None
        if edit:
            if not old:
                return reply("clarify", "Which dish would you like to start with?")
            if len(old) > 1:
                found = [
                    d
                    for d in old
                    if any(w in text.lower().split() for w in d["name"].lower().split())
                ]
                if len(found) != 1:
                    return reply("clarify", "Which cart item should I change?")
                target = found[0]
            if i.action != "swap":
                r = await tool(
                    "add_to_cart",
                    dish_id=target["id"],
                    mode="set",
                    quantity=0 if i.action == "remove" else i.quantity,
                )
                if r.get("code"):
                    return failure(r)
                return await preview() if r["items"] else reply("empty", "Your cart is empty.")
            if i.max_spice:
                i.max_spice = min(i.max_spice, target["spice_level"] - 1)
        limit = state.get("budget")
        qty = target["quantity"] if edit else i.quantity
        remaining = None if limit is None else limit - cart["total"]
        if edit and remaining is not None:
            remaining += target["price"] * qty
        filters = dict(
            max_price=remaining // qty if remaining is not None else None,
            max_eta=state.get("max_eta"),
            min_rating=i.min_rating,
            spice=i.spice,
            max_spice=i.max_spice,
        )

        async def search(query, cuisine, restaurant):
            result = await tool(
                "search_restaurants", query=query or restaurant, cuisine=cuisine, **filters
            )
            return [
                (d, r)
                for r in result["restaurants"]
                if r["is_open"]
                and all(w in r["name"].lower().split() for w in restaurant.lower().split())
                and (
                    not old
                    or cart["restaurant_id"] == r["restaurant_id"]
                    or (edit and len(old) == 1)
                )
                for d in r["dishes"]
                if (not edit or d["id"] != target["id"])
                and (not selected or d["id"] == selected)
                and all(w in d["name"].lower().split() for w in query.lower().split())
            ]

        options = await search(i.query, i.cuisine, i.restaurant)
        if selected and not options:
            return reply(
                "unavailable",
                "That exact choice no longer fits the current menu, basket or preferences. Would you like fresh options?",
            )
        alternatives = False
        if not options and not edit and (i.query or i.restaurant or i.cuisine):
            options = await search("", "", "")
            alternatives = bool(options)
        if not options:
            description = ", ".join(
                str(x)
                for x in [
                    i.query,
                    i.restaurant,
                    i.cuisine,
                    f"₹{limit}" if limit is not None else "",
                    f"{state['max_eta']} min" if state.get("max_eta") else "",
                    "current restaurant" if old else "",
                ]
                if x
            )
            return reply(
                "unavailable",
                f"No open match for {description or 'this request'} within your food preferences. Would you like a different dish or cuisine?",
            )
        preferred = limit if limit is not None else cart.get("default_budget")
        options.sort(
            key=lambda pair: (
                preferred is not None
                and pair[0]["price"] * qty + (0 if edit else cart["total"]) > preferred,
                pair[0]["price"] if i.sort == "cheapest" else 0,
                pair[0]["eta_minutes"] if i.sort == "fastest" else 0,
                -pair[0]["rating"],
                pair[0]["eta_minutes"],
                pair[0]["price"],
            )
        )
        if alternatives or i.action == "show":
            if alternatives:
                i.query = i.cuisine = i.restaurant = ""
            i.action = "find"
            return offer(state, options, i, alternatives)
        d, restaurant = options[0]
        added = await tool(
            "add_to_cart",
            dish_id=d["id"],
            quantity=target["quantity"] if edit else i.quantity,
            replace_cart=edit and len(old) == 1,
        )
        if added.get("code"):
            return failure(added)
        if edit and cart["restaurant_id"] == restaurant["restaurant_id"]:
            await tool("add_to_cart", dish_id=target["id"], mode="set", quantity=0)
        answer = await preview()
        answer["text"] = restaurant["name"] + " · " + answer["text"]
        return answer

    async def execute(turn):
        return {"response": await act(turn["intent"], turn.get("selected"))}

    graph = StateGraph(Turn)
    graph.add_node("understand", plan)
    graph.add_node("tools", execute)
    graph.add_edge(START, "understand")
    graph.add_conditional_edges("understand", lambda t: END if "response" in t else "tools")
    graph.add_edge("tools", END)
    return (await graph.compile().ainvoke({}))["response"]


@router.post("/api/chat")
async def chat(data: Chat, request: Request):
    user = current.get()
    sid = data.session_id or m.uid()
    header = request.headers["authorization"]
    if data.session_id:
        with m.engine.connect() as db:
            if not db.execute(m.sessions.select().filter_by(user_id=user, id=sid)).first():
                raise HTTPException(404, "Unknown session")

    async def stream():
        queue = asyncio.Queue()

        async def work():
            async with locks.setdefault(user, asyncio.Lock()):
                with m.write() as db:
                    state = db.execute(m.sessions.select().filter_by(user_id=user, id=sid)).scalar()
                    if not state:
                        db.execute(m.sessions.insert().values(id=sid, user_id=user, state={}))
                    state = db.scalar(
                        m.sessions.select()
                        .with_only_columns(m.sessions.c.state)
                        .filter_by(user_id=user, id=sid)
                    )
                try:
                    async with connect(header) as client:
                        answer = await converse(
                            client, user, sid, state, data.text, queue.put_nowait, data.dish_id
                        )
                except Exception:
                    import logging

                    logging.exception("Chat tool failure")
                    state.pop("pending", None)
                    answer = reply(
                        "error",
                        "Connection interrupted. Check Orders and your cart before retrying.",
                    )
                with m.write() as db:
                    db.execute(
                        m.sessions.update().filter_by(user_id=user, id=sid).values(state=state)
                    )
                    db.execute(
                        m.messages.insert().values(
                            user_id=user,
                            session_id=sid,
                            data=dict(request=data.text, answer=answer),
                        )
                    )
                display = answer.get("intro", answer["text"]) if data.cards else answer["text"]
                for word in display.split(" "):
                    queue.put_nowait(dict(delta=word + " "))
                queue.put_nowait(dict(done=answer, session_id=sid))

        async def produce():
            try:
                await work()
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(produce())
        while (event := await queue.get()) is not None:
            yield "data: " + json.dumps(event) + "\n\n"
            if "delta" in event:
                await asyncio.sleep(0.008)
        await task

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )
