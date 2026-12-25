import os
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel

from ..auth import Diet, current
from ..commerce import run

server = FastMCP(
    "Twiggy",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=os.getenv("ALLOWED_HOSTS", "localhost:*,127.0.0.1:*,testserver,api:*").split(
            ","
        ),
        allowed_origins=os.getenv("ALLOWED_ORIGINS", "http://localhost:*,http://127.0.0.1:*").split(
            ","
        ),
    ),
)


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str] | None
    prep_minutes: int
    rating: float
    spice_level: int
    quantity: int | None = None
    eta_minutes: int | None = None


class Menu(BaseModel):
    restaurant_id: str
    distance_km: float
    name: str
    cuisine: str
    is_open: bool
    rating: float
    dishes: list[Dish]
    hidden_count: int
    hidden_reasons: dict[str, int]
    eta_minutes: int | None


class Result(BaseModel):
    code: str | None = None
    message: str | None = None
    suggestion: str | None = None
    restaurants: list[Menu] | None = None
    restaurant_id: str | None = None
    distance_km: float | None = None
    name: str | None = None
    cuisine: str | None = None
    is_open: bool | None = None
    rating: float | None = None
    dishes: list[Dish] | None = None
    hidden_count: int | None = None
    hidden_reasons: dict[str, int] | None = None
    items: list[Dish] | None = None
    default_budget: int | None = None
    total: int | None = None
    warnings: list[str] | None = None
    address: str | None = None
    eta_minutes: int | None = None
    confirmation_id: str | None = None
    expires_at: float | None = None
    order_id: str | None = None
    status: str | None = None
    timeline: list[str] | None = None


def call(name, args):
    return Result(**run(current.get(), name, **args))


@server.tool()
def search_restaurants(
    query: str = "",
    cuisine: str = "",
    veg_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    diet: Diet | None = None,
) -> Result:
    """Search safe local menus. Price in INR per dish, ETA in minutes, spice is minimum 1–5. Check is_open."""
    return call("search_restaurants", locals())


@server.tool()
def get_menu(
    restaurant_id: str, exclude_allergens: list[str] | None = None, diet: Diet | None = None
) -> Result:
    """Show safe dishes and counts by reason for hidden dishes."""
    return call("get_menu", locals())


@server.tool()
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set"] = "add",
    replace_cart: bool = False,
    exclude_allergens: list[str] | None = None,
    diet: Diet | None = None,
    combine_restaurants: bool = False,
    additional_ids: list[str] | None = None,
) -> Result:
    """Add dishes together at the same quantity. Opt into mixed restaurants explicitly. Set zero removes one dish."""
    return call("add_to_cart", locals())


@server.tool()
def view_cart() -> Result:
    """Show quantities, current prices, warnings and total."""
    return call("view_cart", locals())


@server.tool()
def preview_order(
    max_total: int | None = None,
    allow_over_budget: bool = False,
    confirm_high_value: bool = False,
    exclude_allergens: list[str] | None = None,
    diet: Diet | None = None,
) -> Result:
    """Check cart and issue a five minute confirmation. Ask before enabling either override."""
    return call("preview_order", locals())


@server.tool()
def place_order(confirmation_id: str) -> Result:
    """Place the exact preview once, only after explicit approval."""
    return call("place_order", locals())


@server.tool()
def track_order(order_id: str) -> Result:
    """Read this user's order progress and remaining ETA."""
    return call("track_order", locals())


@server.tool()
def cancel_order(order_id: str) -> Result:
    """Cancel a placed or accepted order with permission."""
    return call("cancel_order", locals())
