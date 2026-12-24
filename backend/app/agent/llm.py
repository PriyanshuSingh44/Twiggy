import logging
import os
from typing import Literal

from pydantic import BaseModel, Field

from .. import db as m
from ..auth import Diet


class Intent(BaseModel):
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
    sort: Literal["recommended", "cheapest", "fastest"] = "recommended"
    spice: int | None = None
    max_spice: int | None = None


async def understand(text, state, user, sid, local):
    if os.getenv("GENIE_LOCAL_ONLY") == "1" or not os.getenv("OPENROUTER_API_KEY"):
        return local
    from langchain_openai import ChatOpenAI

    for model in dict.fromkeys(
        [os.getenv("OPENROUTER_MODEL"), os.getenv("OPENROUTER_FALLBACK_MODEL")]
    ):
        if not model:
            continue
        try:
            llm = ChatOpenAI(
                model=model,
                api_key=os.environ["OPENROUTER_API_KEY"],
                base_url="https://openrouter.ai/api/v1",
                max_retries=2,
                timeout=15,
                temperature=0,
            )
            response = await llm.bind_tools([Intent], tool_choice="Intent").ainvoke(
                [
                    (
                        "system",
                        "Extract the latest Indian food request. The first user message is context only. "
                        "Use singular English dish keywords in query. Put restaurant names only in restaurant. Never guess a dish. "
                        "Use show for recommendations, clarify for vague requests, find for constrained meals. "
                        "Spice 1 to 5. Extract all allergy exclusions. No approval actions.",
                    ),
                    ("user", "Previous request: " + state.get("last", "")),
                    ("user", text),
                ]
            )
            usage = response.response_metadata.get("token_usage") or response.usage_metadata or {}
            with m.write() as db:
                db.execute(
                    m.usage.insert().values(user_id=user, session_id=sid, model=model, data=usage)
                )
            parsed = Intent(**response.tool_calls[0]["args"])
            parsed.exclude_allergens += local.exclude_allergens
            for field in ("max_total", "max_eta", "min_rating", "spice", "max_spice"):
                if getattr(local, field) is not None:
                    setattr(parsed, field, getattr(local, field))
            if local.action == "show":
                parsed.action = "show"
                if local.cuisine == "desserts":
                    parsed.cuisine = local.cuisine
                    parsed.query = local.query
            return parsed
        except Exception as exc:
            logging.warning("Planner failed for %s (%s)", model, type(exc).__name__)
    return local
