import asyncio
import logging
import os
from typing import Literal

import httpx
from pydantic import BaseModel, Field, PrivateAttr

from .. import db as m
from ..auth import Diet


class Intent(BaseModel):
    _planner: str = PrivateAttr(default="Local parser")
    action: Literal[
        "find", "swap", "quantity", "clarify", "preview", "remove", "track", "cancel", "show"
    ] = "find"
    query: str = Field(default="", max_length=100)
    restaurant: str = Field(default="", max_length=100)
    cuisine: str = ""
    quantity: int = Field(default=1, ge=1, le=100)
    diet: Diet = "nonveg"
    exclude_allergens: list[str] = []
    max_eta: int | None = None
    max_total: int | None = None
    min_rating: float | None = Field(default=None, ge=0, le=5)
    sort: Literal["recommended", "cheapest", "fastest", "nearest"] = "recommended"
    choose_for_me: bool = Field(
        default=False, description="Customer delegates picking a match to order, not browsing."
    )
    spice: int | None = None
    max_spice: int | None = None


async def understand(text, state, user, sid, local):
    if local.action in {"preview", "quantity", "remove", "track", "cancel"}:
        return local
    if (
        local.action == "show"
        and local.sort == "recommended"
        and (local.cuisine == "desserts" or local.spice)
    ):
        return local
    if os.getenv("GENIE_LOCAL_ONLY") == "1" or not os.getenv("OPENROUTER_API_KEY"):
        return local
    instructions = (
                        "Extract the latest Indian food request. The first user message is context only. "
                        "Use singular English dish keywords in query. Put restaurant names only in restaurant. Never guess a dish. "
                        "Use show for recommendations, clarify for vague requests, find for constrained meals. "
                        "Correct speech errors and misspellings. For orders delegating the choice, use find and choose_for_me=true. "
                        "For proximity use sort=nearest, for shortest delivery time use fastest. "
                        "Never put a selection criterion into restaurant. Use an empty restaurant unless a business is named. "
                        "When a specific dish is named, leave cuisine empty unless explicitly specified. "
                        "Do not choose for the user if they ask to see options. "
                        "Spice 1 to 5. Extract all allergy exclusions. No approval actions."
    )
    messages = [
        {"role":"system","content":instructions},
        {"role":"user","content":"Previous request: " + state.get("last","")},
        {"role":"user","content":text},
    ]
    tool = {"name":"Intent","parameters":Intent.model_json_schema()}
    models = dict.fromkeys([os.getenv("OPENROUTER_MODEL"), os.getenv("OPENROUTER_FALLBACK_MODEL")])
    for model in models:
        if not model:
            continue
        try:
            # Bound the whole call, including providers that send keepalives while queued.
            async with asyncio.timeout(12), httpx.AsyncClient(timeout=11) as client:
                response = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization":"Bearer "+os.environ["OPENROUTER_API_KEY"]},
                    json=dict(model=model,temperature=0,messages=messages,
                        reasoning={"enabled":False},max_tokens=512,
                        tools=[{"type":"function","function":tool}],
                        tool_choice={"type":"function","function":{"name":"Intent"}}),
                )
                response.raise_for_status()
                payload=response.json()
            usage=payload.get("usage") or {}
            with m.write() as db:
                db.execute(
                    m.usage.insert().values(user_id=user, session_id=sid, model=model, data=usage)
                )
            call=payload["choices"][0]["message"]["tool_calls"][0]["function"]
            if call["name"]!="Intent":
                continue
            parsed=Intent.model_validate_json(call["arguments"])
            parsed._planner = f"OpenRouter · {model}"
            if local.sort != "recommended":
                parsed.sort = local.sort
            if local.choose_for_me:
                parsed.choose_for_me = True
                parsed.action = local.action
                parsed.restaurant = local.restaurant
                if local.query:
                    parsed.query = local.query
                    parsed.cuisine = local.cuisine
            if "quantity" in local.model_fields_set:
                parsed.quantity = local.quantity
            if (
                local.query
                and (parsed.action == "clarify" or not parsed.query)
                and local.action in {"find", "show"}
            ):
                parsed.query = local.query
                parsed.action = local.action
            parsed.exclude_allergens += local.exclude_allergens
            for field in ("max_total", "max_eta", "min_rating", "spice", "max_spice"):
                if getattr(local, field) is not None:
                    setattr(parsed, field, getattr(local, field))
            if local.action == "show":
                parsed.action = "show"
                parsed.choose_for_me = False
                if local.cuisine == "desserts":
                    parsed.cuisine = local.cuisine
                    parsed.query = local.query
            if parsed.action == "find" and parsed.sort == "nearest":
                parsed.choose_for_me = True
            return parsed
        except Exception as exc:
            logging.warning("Planner failed for %s (%s)", model, type(exc).__name__)
    local._planner = "Local fallback · OpenRouter unavailable"
    return local
