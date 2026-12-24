import asyncio
import os

import httpx

from backend.app.agent.client import connect


async def main():
    token = httpx.post(
        os.getenv("API_URL", "http://127.0.0.1:8765") + "/api/eval/token",
        json=dict(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500),
    ).json()["token"]
    async with connect("Bearer " + token) as client:
        tools = (await client.list_tools()).tools
        assert len(tools) == 8 and all(t.outputSchema for t in tools)

        async def call(name, **kw):
            res = await client.call_tool(name, kw)
            assert not res.isError, res.content
            out = res.structuredContent
            print(name, out.get("code") or out.get("status") or "ok")
            return out

        rs = (await call("search_restaurants", max_price=500))["restaurants"]
        r = next(r for r in rs if r["is_open"])
        await call("get_menu", restaurant_id=r["restaurant_id"])
        await call("add_to_cart", dish_id=r["dishes"][0]["id"])
        await call("view_cart")
        cid = (await call("preview_order"))["confirmation_id"]
        oid = (await call("place_order", confirmation_id=cid))["order_id"]
        assert (await call("place_order", confirmation_id=cid))["code"] == "INVALID_CONFIRMATION"
        await call("track_order", order_id=oid)
        assert (await call("cancel_order", order_id=oid))["status"] == "CANCELLED"


if __name__ == "__main__":
    asyncio.run(main())
