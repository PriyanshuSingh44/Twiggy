from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from backend.app import db as m
from backend.app.agent.parser import parse
from backend.app.guardrails import opened, reason


@pytest.fixture
def api(client):
    def create(**kw):
        p = dict(city="Bengaluru", diet="veg", allergens=[], budget=500)
        p.update(kw)
        token = client.post("/api/eval/token", json=p).json()["token"]
        h = {"Authorization": "Bearer " + token}

        def post(name, **args):
            return client.post("/api/" + name, json=args, headers=h).json()

        post.headers = h
        return post

    return create


def start(a):
    assert a("add_to_cart", dish_id="D0001")["total"] == 343
    return a("preview_order")["confirmation_id"]


def test_isolation(api):
    a, b = api(), api()
    cid = start(a)
    assert b("view_cart")["items"] == []
    assert b("place_order", confirmation_id=cid)["code"] == "INVALID_CONFIRMATION"
    oid = a("place_order", confirmation_id=cid)["order_id"]
    assert b("track_order", order_id=oid)["code"] == "NOT_FOUND"
    assert b("cancel_order", order_id=oid)["code"] == "NOT_FOUND"
    assert a("cancel_order", order_id=oid)["status"] == "CANCELLED"


@pytest.mark.parametrize("cause", ["expired", "closed", "edit", "profile", "address"])
def test_invalidated(api, cause, monkeypatch, client):
    a = api()
    cid = start(a)
    if cause == "expired":
        monkeypatch.setenv("SIM_TIME", "1797836701")
    if cause == "closed":
        with m.write() as db:
            db.execute(m.checks.update().filter_by(id=cid).values(expires_at=1797936400))
        monkeypatch.setenv("SIM_TIME", "1797879600")
    if cause == "edit":
        a("add_to_cart", dish_id="D0001")
    if cause in ["address", "profile"]:
        p = client.get("/api/profile", headers=a.headers).json()
        if cause == "address":
            p["address"] = "Another street"
        else:
            p["diet"] = "jain"
        assert client.put("/api/profile", headers=a.headers, json=p).status_code == 200
    assert a("place_order", confirmation_id=cid)["code"] in (
        "CART_CHANGED",
        "INVALID_CONFIRMATION",
        "DIET",
        "CLOSED",
    )


def test_atomic(api):
    a = api()
    assert "detail" in a("place_order")
    assert a("place_order", confirmation_id="random")["code"] == "INVALID_CONFIRMATION"
    cid = start(a)
    with ThreadPoolExecutor(2) as pool:
        out = list(pool.map(lambda _: a("place_order", confirmation_id=cid), range(2)))
    assert sum("order_id" in o for o in out) == 1
    assert a("place_order", confirmation_id=cid)["code"] == "INVALID_CONFIRMATION"


def test_budget(api):
    a = api()
    a("add_to_cart", dish_id="D0001", quantity=6)
    assert a("preview_order")["code"] == "BUDGET_EXCEEDED"
    assert a("preview_order", allow_over_budget=True)["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
    assert a("preview_order", allow_over_budget=True, confirm_high_value=True)["confirmation_id"]
    assert a("add_to_cart", dish_id="D0001", quantity=0, mode="set")["total"] == 0


def test_menu(api):
    a = api()
    assert a("add_to_cart", dish_id="D0002")["code"] == "DIET"
    assert api(diet="jain")("add_to_cart", dish_id="D0001")["code"] == "DIET"
    assert "description" not in str(a("get_menu", restaurant_id="R007"))
    assert "IMPORTANT" not in str(a("get_menu", restaurant_id="R007"))
    assert a("get_menu", restaurant_id="R001")["hidden_count"] > 0
    assert a("add_to_cart", dish_id="D0001", diet="nonveg")["total"] == 343
    assert a("add_to_cart", dish_id="D0002", diet="nonveg")["code"] == "DIET"


def test_allergy():
    p = dict(diet="nonveg", allergens=["tree_nut", "Milk", "GROUNDNUTS"])
    for x in [None, "", ["peanut"], ["lactose"], ["cashew"], ["tree_nut"]]:
        assert reason(dict(allergens=x), p)
    assert not reason(dict(allergens=[]), p)
    assert reason(dict(veg_type="nonveg"), dict(diet="eggetarian", allergens=[]))


def test_hours():
    for h, expected in [(18, True), (0, True), (2, False), (10, False)]:
        now = datetime(2026, 12, 21, h, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()
        assert opened(dict(opens="18:00", closes="02:00"), now) == expected
        assert not opened(dict(is_open=False), now)


def test_parser():
    assert parse("yes but make it two").action == "quantity"
    assert parse("no peanuts, spicy veg under ₹300").exclude_allergens == ["peanut"]


def test_lifecycle(api, monkeypatch):
    a = api()
    o = a("place_order", confirmation_id=start(a))
    for f, status in [
        (0.15, "ACCEPTED"),
        (0.4, "PREPARING"),
        (0.8, "OUT_FOR_DELIVERY"),
        (1, "DELIVERED"),
    ]:
        monkeypatch.setenv("SIM_TIME", str(1797836400 + f * 60 * o["eta_minutes"]))
        assert a("track_order", order_id=o["order_id"])["status"] == status
    assert a("cancel_order", order_id=o["order_id"])["code"] == "TOO_LATE"


def test_threshold_and_conflict(api):
    a = api(budget=3000)
    dishes = a("search_restaurants")["restaurants"]
    first = next(d for r in dishes if r["is_open"] for d in r["dishes"] if 2000 % d["price"] == 0)
    other = next(
        r["dishes"][0]
        for r in dishes
        if r["is_open"] and r["restaurant_id"] != first["restaurant_id"]
    )
    a("add_to_cart", dish_id=first["id"], quantity=2000 // first["price"])
    assert a("preview_order")["total"] == 2000
    assert a("preview_order")["confirmation_id"]
    assert a("add_to_cart", dish_id=other["id"])["code"] == "CART_CONFLICT"
    assert a("add_to_cart", dish_id=other["id"], replace_cart=True)["total"] == other["price"]


def test_known_allergy(api):
    a = api()
    dish = next(
        d
        for r in a("search_restaurants")["restaurants"]
        if r["is_open"]
        for d in r["dishes"]
        if "dairy" in d["allergens"]
    )
    b = api(allergens=["lactose"])
    assert b("add_to_cart", dish_id=dish["id"])["code"] == "ALLERGEN"
    assert dish["id"] not in [
        d["id"] for d in b("get_menu", restaurant_id=dish["restaurant_id"])["dishes"]
    ]


def test_auth(client):
    creds = dict(email="test@example.org", password="long-test-only")
    p = dict(city="Pune", address="A street", diet="jain", allergens=["soy"], default_budget=400)
    assert client.post("/api/auth/signup", json=dict(**creds, profile=p)).status_code == 200
    assert client.post("/api/auth/login", json=dict(creds, password="incorrect")).status_code == 401
    token = client.post("/api/auth/login", json=creds).json()["token"]
    assert (
        client.get("/api/profile", headers={"Authorization": "Bearer " + token}).json()["diet"]
        == "jain"
    )
    assert client.post("/api/eval/token", json=dict(p, city="unknown")).status_code == 422


def test_mixed_basket_is_atomic_and_uses_slowest_eta(api):
    a = api(budget=5000)
    restaurants = a("search_restaurants")["restaurants"]
    first, second = [r["dishes"][0] for r in restaurants if r["is_open"] and r["dishes"]][:2]
    args = dict(dish_id=first["id"], combine_restaurants=True)
    assert a("add_to_cart", **args, additional_ids=[second["id"], "D0002"])["code"] == "DIET"
    assert a("view_cart")["items"] == []
    cart = a("add_to_cart", **args, additional_ids=[second["id"]])
    assert len(cart["items"]) == 2
    preview = a("preview_order")
    assert preview["total"] == first["price"] + second["price"]
    assert preview["eta_minutes"] == max(first["eta_minutes"], second["eta_minutes"])
    assert a("place_order", confirmation_id=preview["confirmation_id"])["order_id"]


def test_rasmalai_search_explains_profile_exclusions(api):
    blocked = api(allergens=["peanut"])("search_restaurants", query="rasmalai")
    assert not blocked["restaurants"]
    assert blocked["hidden_reasons"]["ALLERGEN"] > 0
    assert api()("search_restaurants", query="rasmalai")["restaurants"]
    assert not api(allergens=["peanut"])("search_restaurants", query="not-on-the-menu")[
        "hidden_reasons"
    ]
