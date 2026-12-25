import json
import os
import time
from collections import Counter

from sqlalchemy import select

from .. import db as m
from ..guardrails import distance_km, eta, opened, reason, tighten


def clock():
    return float(os.getenv("SIM_TIME") or time.time())


def error(
    code, msg="That action is unavailable.", suggestion="Review your cart or choose another dish."
):
    return dict(code=code, message=msg, suggestion=suggestion)


def run(user, name, **args):
    with m.write(user) as db:

        def one(t, **where):
            return db.execute(t.select().filter_by(**where)).mappings().first()

        p = dict(one(m.profiles, user_id=user))
        now = clock()
        if name in ("track_order", "cancel_order"):
            o = one(m.orders, user_id=user, id=args["order_id"])
            if not o:
                return error("NOT_FOUND")
            elapsed = (now - o.placed_at) * float(os.getenv("SIM_SPEED", "1")) / 60
            times = dict(PLACED=0, ACCEPTED=0.1, PREPARING=0.25, OUT_FOR_DELIVERY=0.7, DELIVERED=1)
            timeline = [s for s, f in times.items() if f * o.eta_minutes <= elapsed] or ["PLACED"]
            if o.cancelled_at is not None:
                timeline.append("CANCELLED")
            if name == "cancel_order":
                if timeline[-1] not in ("PLACED", "ACCEPTED"):
                    return error(
                        "TOO_LATE", "Cancellation is no longer available.", "Track your order."
                    )
                db.execute(
                    m.orders.update()
                    .filter_by(id=o.id, user_id=user)
                    .values(cancelled_at=now, status="CANCELLED")
                )
                timeline.append("CANCELLED")
            return dict(
                order_id=o.id,
                status=timeline[-1],
                timeline=timeline,
                eta_minutes=0
                if timeline[-1] == "CANCELLED"
                else max(0, o.eta_minutes - int(elapsed)),
            )
        p = tighten(
            p,
            dict(diet=args.get("diet") or "nonveg", allergens=args.get("exclude_allergens") or []),
        )
        rs = {
            r["id"]: r
            for r in db.execute(select(m.restaurants.c.data)).scalars()
            if r["city"] == p["city"]
        }
        if name in ("search_restaurants", "get_menu"):
            menu = name == "get_menu"
            result = []
            excluded: Counter[str] = Counter()
            words = (args.get("query") or "").lower().split()
            for rid, r in sorted(rs.items()):
                if menu and rid != args["restaurant_id"]:
                    continue
                if (args.get("cuisine") or "").lower() not in r["cuisine"].lower() or r[
                    "rating"
                ] < (args.get("min_rating") or 0):
                    continue
                hidden = Counter()
                matches = []
                for d in db.execute(select(m.dishes.c.data).filter_by(restaurant_id=rid)).scalars():
                    why = reason(d, p)
                    if why:
                        hidden[why] += 1
                        if (
                            words
                            and all(w in d["name"].lower().split() for w in words)
                            and opened(r, now)
                        ):
                            excluded[why] += 1
                        continue
                    minutes = eta(r, p, d["prep_minutes"])
                    if args.get("veg_only") and d["veg_type"] != "veg":
                        continue
                    if any(
                        args.get(k) is not None and v > args[k]
                        for k, v in [
                            ("max_price", d["price"]),
                            ("max_eta", minutes),
                            ("max_spice", d["spice_level"]),
                        ]
                    ):
                        continue
                    if d["spice_level"] < (args.get("spice") or 0):
                        continue
                    if not any(
                        all(w in field.lower() for w in words)
                        for field in (r["name"], r["cuisine"], d["name"])
                    ):
                        continue
                    matches.append(dict(d, eta_minutes=minutes))
                obj = dict(
                    restaurant_id=rid,
                    distance_km=distance_km(r, p),
                    name=r["name"],
                    rating=r["rating"],
                    cuisine=r["cuisine"],
                    is_open=opened(r, now),
                    dishes=matches,
                    hidden_count=sum(hidden.values()),
                    hidden_reasons=dict(hidden),
                    eta_minutes=min((d["eta_minutes"] for d in matches), default=None),
                )
                if menu:
                    return obj
                if matches:
                    result.append(obj)
            if menu:
                return error("NOT_FOUND")
            return dict(restaurants=result, hidden_reasons=dict(excluded))
        cart = one(m.carts, user_id=user)
        table = m.items

        def lines():
            return [
                dict(data, quantity=q)
                for data, q in db.execute(
                    select(m.dishes.c.data, table.c.quantity)
                    .join(table)
                    .where(table.c.cart_id == cart.id)
                    .order_by(table.c.dish_id)
                )
            ]

        def clear():
            db.execute(table.delete().filter_by(cart_id=cart.id))

        rid = cart.restaurant_id
        if name == "add_to_cart":
            extra = args.get("additional_ids") or []
            combine = args.get("combine_restaurants", False)
            if extra and (not combine or args["mode"] != "add" or len(extra) > 499):
                return error("INVALID_SELECTION")
            if combine and args["replace_cart"]:
                return error("INVALID_SELECTION")
            existing = {i["id"]: i["quantity"] for i in lines()}
            batch = {}
            if extra:
                if len(set(extra)) != len(extra) or args["dish_id"] in extra:
                    return error("INVALID_SELECTION")
                for item in db.execute(m.dishes.select().where(m.dishes.c.id.in_(extra))):
                    if item.restaurant_id not in rs:
                        return error("NOT_FOUND")
                    if why := reason(item.data, p):
                        return error(why, "This selection conflicts with your food preferences.")
                    if not opened(rs[item.restaurant_id], now):
                        return error("CLOSED")
                    qty = existing.get(item.id, 0) + args["quantity"]
                    if not 1 <= qty <= 100:
                        return error("INVALID_QUANTITY")
                    batch[item.id] = dict(
                        cart_id=cart.id,
                        dish_id=item.id,
                        quantity=qty,
                        unit_price=item.data["price"],
                    )
                if len(batch) != len(extra):
                    return error("NOT_FOUND")
            row = one(m.dishes, id=args["dish_id"])
            if not row or row.restaurant_id not in rs:
                return error("NOT_FOUND")
            q = args["quantity"]
            if args["mode"] == "add":
                if q <= 0:
                    return error("INVALID_QUANTITY")
                q += existing.get(row.id, 0)
            if not 0 <= q <= 100:
                return error("INVALID_QUANTITY")
            if q:
                if why := reason(row.data, p):
                    return error(why, "This dish conflicts with your profile.")
                if not opened(rs[row.restaurant_id], now):
                    return error("CLOSED")
                if existing and row.id not in existing and not combine and rid != row.restaurant_id:
                    if not args["replace_cart"]:
                        return error(
                            "CART_CONFLICT",
                            "Your cart belongs to another restaurant.",
                            "Confirm replacement or keep the existing restaurant.",
                        )
                    clear()
                rid = row.restaurant_id
            db.execute(table.delete().filter_by(cart_id=cart.id, dish_id=row.id))
            if q:
                db.execute(
                    table.insert().values(
                        cart_id=cart.id, dish_id=row.id, quantity=q, unit_price=row.data["price"]
                    )
                )
            if batch:
                db.execute(
                    table.delete().where(table.c.cart_id == cart.id, table.c.dish_id.in_(extra))
                )
                db.execute(table.insert(), list(batch.values()))
            restaurants_in_cart = {i["restaurant_id"] for i in lines()}
            rid = next(iter(restaurants_in_cart)) if len(restaurants_in_cart) == 1 else None
            db.execute(
                m.carts.update()
                .filter_by(id=cart.id)
                .values(restaurant_id=rid, version=cart.version + 1)
            )
        items = lines()
        total = sum(i["price"] * i["quantity"] for i in items)
        result = dict(items=items, total=total, restaurant_id=rid)
        fingerprint = m.digest(
            json.dumps(
                [cart.version, result, p["address"], p["city"], p["lat"], p["lng"]], sort_keys=True
            )
        )
        placing = name == "place_order"
        if placing:
            c = one(m.checks, id=args.get("confirmation_id"), user_id=user, cart_id=cart.id)
            if not c or c.used_at is not None or c.expires_at <= now:
                return error(
                    "INVALID_CONFIRMATION",
                    "Confirmation missing, expired or used.",
                    "Preview again.",
                )
            if c.cart_hash != fingerprint:
                return error("CART_CHANGED")
            args = c.policy
            p = tighten(p, args["constraints"])
        warnings = [why for i in items if (why := reason(i, p))]
        if any(
            i["restaurant_id"] not in rs or not opened(rs[i["restaurant_id"]], now) for i in items
        ):
            warnings.append("CLOSED")
        if name in ("add_to_cart", "view_cart"):
            return dict(result, warnings=warnings, default_budget=p["default_budget"])
        if not items:
            return error("EMPTY_CART")
        if warnings:
            return error(warnings[0])
        limit = args.get("max_total")
        if limit is None:
            limit = p["default_budget"]
        if limit is not None and total > limit and not args.get("allow_over_budget"):
            return dict(
                error(
                    "BUDGET_EXCEEDED",
                    f"₹{total} exceeds ₹{limit}.",
                    "Approve this amount or edit the cart.",
                ),
                **result,
            )
        if total > 2000 and not args.get("confirm_high_value"):
            return dict(
                error(
                    "HIGH_VALUE_CONFIRMATION_REQUIRED",
                    f"₹{total} is above ₹2,000.",
                    "Approve the high value before preview.",
                ),
                **result,
            )
        minutes = max(eta(rs[i["restaurant_id"]], p, i["prep_minutes"]) for i in items)
        result.update(address=p["address"], eta_minutes=minutes)
        if not placing:
            cid = m.uid()
            db.execute(
                m.checks.insert().values(
                    id=cid,
                    user_id=user,
                    cart_id=cart.id,
                    cart_hash=fingerprint,
                    total=total,
                    expires_at=now + 300,
                    policy=dict(args, constraints=dict(diet=p["diet"], allergens=p["allergens"])),
                )
            )
            return dict(result, confirmation_id=cid, expires_at=now + 300)
        if not db.execute(
            m.checks.update()
            .filter_by(id=c.id, user_id=user, used_at=None)
            .where(m.checks.c.expires_at > now)
            .values(used_at=now)
        ).rowcount:
            return error("INVALID_CONFIRMATION")
        oid = m.uid()
        result.pop("restaurant_id")
        db.execute(
            m.orders.insert().values(
                **result, id=oid, user_id=user, confirmation_id=c.id, status="PLACED", placed_at=now
            )
        )
        clear()
        db.execute(
            m.carts.update()
            .filter_by(id=cart.id)
            .values(restaurant_id=None, version=cart.version + 1)
        )
        return dict(result, order_id=oid, status="PLACED")
