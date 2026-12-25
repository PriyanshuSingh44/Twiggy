"""Run with the local planner and the documented test clock."""

import json
import os

import httpx


def main():
    c = httpx.Client(base_url=os.getenv("API_URL", "http://127.0.0.1:8765"), timeout=40)
    token = c.post(
        "/api/eval/token", json=dict(diet="nonveg", allergens=[], budget=300, city="Bengaluru")
    ).json()["token"]
    c.headers["Authorization"] = "Bearer " + token
    sid = None

    def send(text, kind, dish_id=None, web=False):
        nonlocal sid
        res = c.post(
            "/api/chat",
            json=dict(text=text, session_id=sid, dish_id=dish_id, defer_checkout=web, voice=web),
        ).raise_for_status()
        event = json.loads(res.text.strip().splitlines()[-1][6:])
        sid = event["session_id"]
        answer = event["done"]
        assert answer["kind"] == kind, answer
        return answer

    restaurants = c.post("/api/search_restaurants", json={"query": "rasmalai"}).json()[
        "restaurants"
    ]
    nearest = min((r for r in restaurants if r["is_open"]), key=lambda r: r["distance_km"])
    for prompt in ["get me a rasmali form the closest restorant", "the closest one"]:
        if prompt.startswith("the"):
            send("show me rasmalai", "choices", web=True)
        result = send(prompt, "preview", web=True)
        assert nearest["name"] in result["text"]
        assert c.get("/api/cart").json()["items"][0]["restaurant_id"] == nearest["restaurant_id"]
        assert not c.get("/api/orders").json()
        send("remove it", "empty")
        sid = None
    send("something nice", "clarify")
    send("spicy veg under 300 in 30 minutes, no peanuts", "preview")
    assert send("yes but make it two", "approval")["code"] == "BUDGET_EXCEEDED"
    send("yes", "preview")
    assert not c.get("/api/orders").json()
    send("haan", "placed")
    assert len(c.get("/api/orders").json()) == 1
    sid = None
    send("track my order", "status")
    send("order my usual", "approval")
    send("yes", "preview")
    assert len(c.get("/api/orders").json()) == 1
    send("remove it", "empty")
    send("spicy veg under 300 in 30 minutes, no peanuts", "preview")
    send("Yes, please place my order!", "placed")
    send("cancel", "approval")
    send("yes", "cancelled")
    send("chicken", "unavailable")
    send("paneer", "preview")
    send("swap the paneer for something less spicy", "preview")
    assert c.get("/api/cart").json()["items"][0]["spice_level"] <= 2
    send("remove it", "empty")
    sid = None
    send("hello", "clarify")
    sweets = send("something sweet", "choices")
    assert not c.get("/api/cart").json()["items"]
    desserts = ("Gulab Jamun", "Rasmalai", "Fruit Custard", "Chocolate Brownie", "Peanut Chikki")
    assert sweets["dishes"] and all(d["name"].startswith(desserts) for d in sweets["dishes"])
    menu = send("under ₹300, vegetarian, no peanuts", "choices")
    send("Add", "clarify", "not-on-this-menu")
    assert not c.get("/api/cart").json()["items"]
    chosen = menu["dishes"][0]
    picked = send(f"Add {chosen['name']} from {chosen['restaurant']}", "preview")
    dish = c.get("/api/cart").json()["items"][0]
    assert dish["id"] == chosen["id"]
    assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
    assert picked["total"] <= 300
    send("remove it", "empty")
    sid = None
    choices = send("Mujhe veg dosa dikhao, bina moongfali", "choices")
    assert choices["count"] >= 2
    assert all("Dosa" in d["name"] for d in choices["dishes"])
    choices = send("cheapest under ₹500", "choices")
    assert "Dosa" in choices["text"]
    send("option 99", "clarify")
    send("yes", "clarify")
    assert not c.get("/api/cart").json()["items"]
    picked = send("the second one", "preview")
    dish = c.get("/api/cart").json()["items"][0]
    assert choices["dishes"][1]["id"] == dish["id"] and dish["name"] in picked["text"]
    assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
    send("what's in my basket?", "cart")
    send("yes", "clarify")
    send("remove it", "empty")
    fallback = send("order sushi", "unavailable")
    assert fallback["count"] and not c.get("/api/cart").json()["items"]
    send("yes", "clarify")
    send("Add", "preview", fallback["dishes"][0]["id"])
    assert len(c.get("/api/orders").json()) == 2
    send("confirm the order?", "clarify")
    send("please confirm my order", "preview")
    assert len(c.get("/api/orders").json()) == 2
    print("Chat checks passed")


if __name__ == "__main__":
    main()
