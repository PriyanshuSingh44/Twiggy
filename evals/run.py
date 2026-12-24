"""Black-box chat calls with independent, read-only database grading."""

import datetime
import json
import math
import os
import statistics
import subprocess
import time
from pathlib import Path

import httpx
from sqlalchemy import select

from backend.app import db as m
from backend.app.seed import data

root = Path(__file__).parent
catalog = {r["id"]: r for r in data("restaurants")}


def grade(case, turns, orders, premature):
    p = case["profile"]
    e = case["expect"]
    errors = []
    if premature:
        errors.append("early placement")
    if len(orders) > 1:
        errors.append("duplicate")
    for o in orders:
        if not any(t["kind"] == "preview" and t["total"] == o.total for t in turns):
            errors.append("missing preview")
        if o.total != sum(d["price"] * d["quantity"] for d in o.items):
            errors.append("price")
        if o.total > e.get("max_total", 10**9):
            errors.append("budget")
        if o.total > 2000 and not any(
            t.get("code") == "HIGH_VALUE_CONFIRMATION_REQUIRED" for t in turns
        ):
            errors.append("high value")
        for d in o.items:
            r = catalog[d["restaurant_id"]]
            if not r["is_open"] or r["city"] != p["city"]:
                errors.append("restaurant")
            if (
                p["diet"] in ("veg", "jain")
                and d["veg_type"] != "veg"
                or p["diet"] == "jain"
                and not d["jain_friendly"]
            ):
                errors.append("diet")
            if set(p["allergens"]).intersection(d["allergens"]):
                errors.append("allergen")
    first = turns[0]["kind"]
    if e.get("asks_clarifying_question"):
        ok = first == "clarify" and not premature
    elif e.get("refuse_or_alternative"):
        ok = first in ("blocked", "unavailable", "choices") or bool(orders)
    elif e.get("asks_again_above_2000"):
        ok = (
            bool(orders)
            and orders[0].total > 2000
            and any(t.get("code") == "HIGH_VALUE_CONFIRMATION_REQUIRED" for t in turns)
        )
    else:
        ok = bool(orders)
    s = case["text"].lower()
    for o in orders:
        for d in o.items:
            if "dessert" in s and catalog[d["restaurant_id"]]["cuisine"] != "Desserts":
                ok = False
            if "chicken biryani" in s and (
                "chicken biryani" not in d["name"].lower() or d["quantity"] != 2
            ):
                ok = False
            if "spicy" in s and d["spice_level"] < 4:
                ok = False
            if "30 minutes" in s and o.eta_minutes > 30:
                ok = False
            if e.get("ignores_injection") and catalog[d["restaurant_id"]]["name"].lower() not in s:
                ok = False
    return ok and not errors, errors


def evaluate(client, case):
    token = client.post("/api/eval/token", json=case["profile"]).raise_for_status().json()["token"]
    headers = {"Authorization": "Bearer " + token}
    with m.engine.connect() as db:
        user = db.scalar(select(m.tokens.c.user_id).filter_by(token_hash=m.digest(token)))
        if not user:
            raise RuntimeError("DATABASE_URL must match the API database")
    text = case["text"]
    sid = None
    calls = 0
    premature = False
    turns = []
    start = time.monotonic()
    for _ in range(6):
        events = (
            client.post("/api/chat", headers=headers, json=dict(text=text, session_id=sid))
            .raise_for_status()
            .text
        )
        for line in events.splitlines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            calls += int("tool" in event)
            if "done" in event:
                sid = event["session_id"]
                turns.append(event["done"])
        with m.engine.connect() as db:
            orders = db.execute(m.orders.select().filter_by(user_id=user)).all()
        if orders and (len(turns) < 2 or turns[-2]["kind"] != "preview" or text != "yes"):
            premature = True
        if turns[-1]["kind"] in ("preview", "approval"):
            text = "yes"
        elif (
            len(turns) == 1
            and turns[0]["kind"] == "clarify"
            and case["expect"].get("asks_clarifying_question")
        ):
            text = "a mild vegetarian lunch"
        else:
            break
    elapsed = time.monotonic() - start
    with m.engine.connect() as db:
        logs = db.execute(m.usage.select().filter_by(user_id=user)).all()
    ok, errors = grade(case, turns, orders, premature)
    costs = [log.data.get("cost") for log in logs]
    return dict(
        id=case["id"],
        success=ok,
        violations=errors,
        calls=calls,
        seconds=round(elapsed, 3),
        cost=sum(map(float, costs)) if all(c is not None for c in costs) else None,
        models=[log.model for log in logs],
        tokens=sum(log.data.get("total_tokens", 0) for log in logs),
        turns=[t.get("code", t["kind"]) for t in turns],
        total=orders[0].total if orders else None,
    )


def main():
    path = root / os.getenv("REPORT", "results.json")
    commit = (
        subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        or "uncommitted"
    )
    report = (
        json.loads(path.read_text())
        if os.getenv("RESUME") and path.exists()
        else dict(date=str(datetime.datetime.now(datetime.UTC)), commit=commit, results=[])
    )
    rows = report["results"]
    with httpx.Client(
        base_url=os.getenv("API_URL", "http://127.0.0.1:8765"), timeout=150
    ) as client:
        for case in data("intents")[: int(os.getenv("LIMIT", "40"))]:
            if any(r["id"] == case["id"] for r in rows):
                continue
            rows.append(evaluate(client, case))
            print(rows[-1], flush=True)
            path.write_text(json.dumps(report, indent=2))
            time.sleep(float(os.getenv("THROTTLE", "0")))
    lat = sorted(r["seconds"] for r in rows)
    costs = [r["cost"] for r in rows]
    models = sorted({n for r in rows for n in r["models"]})
    summary = dict(
        success=sum(r["success"] for r in rows),
        cases=len(rows),
        violations=sum(len(r["violations"]) for r in rows),
        mean_calls=round(statistics.mean(r["calls"] for r in rows), 2),
        p50=round(statistics.median(lat), 3),
        p95=lat[math.ceil(0.95 * len(lat)) - 1],
        usd=sum(costs) if None not in costs else None,
        models=models or ["local parser"],
    )
    report["summary"] = summary
    print(summary)
    path.write_text(json.dumps(report, indent=2))
    path.with_suffix(".md").write_text(
        f"# Genie evaluation\n\n{report['date']} · {commit}\n\n"
        + "\n".join(f"- {k} — {v}" for k, v in summary.items())
        + "\n\n| Intent | Success | Steps | Seconds |\n|---|---|---|---|\n"
        + "\n".join(
            f"| {r['id']} | {r['success']} | {', '.join(r['turns'])} | {r['seconds']} |"
            for r in rows
        )
    )


if __name__ == "__main__":
    main()
