import math
import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo


def clean(value):
    return " ".join(
        "".join(
            c
            for c in re.sub("<[^>]*>", "", str(value))
            if not unicodedata.category(c).startswith("C") and c not in "<>[]*`"
        ).split()
    )[:90]


def norm(x):
    key = " ".join(x.lower().replace("_", " ").replace("-", " ").split()).removesuffix("s")
    return {
        "groundnut": "peanut",
        "ground nut": "peanut",
        "milk": "dairy",
        "lactose": "dairy",
        "paneer": "dairy",
        "cheese": "dairy",
        "butter": "dairy",
        "yogurt": "dairy",
        "soya": "soy",
        "tree nut": "nut",
        "wheat": "gluten",
        "prawn": "shellfish",
        "shrimp": "shellfish",
        "crab": "shellfish",
    }.get(key, key)


def reason(d, p):
    veg = d.get("veg_type") == "veg"
    if not {
        "nonveg": True,
        "eggetarian": veg or d.get("veg_type") == "egg",
        "veg": veg,
        "jain": veg and d.get("jain_friendly") is True,
    }[p["diet"]]:
        return "DIET"
    if p["allergens"]:
        a = d.get("allergens")
        if not isinstance(a, list) or any(
            not isinstance(x, str) or not norm(x) or norm(x) in {"unknown", "n/a", "none", "?"}
            for x in a
        ):
            return "UNKNOWN_ALLERGENS"
        bad = set(map(norm, p["allergens"]))
        for x in a:
            k = norm(x)
            if (
                k in bad
                or (
                    "nut" in bad
                    and k in {"peanut", "almond", "cashew", "walnut", "pistachio", "hazelnut"}
                )
                or (
                    k == "nut"
                    and bad & {"peanut", "almond", "cashew", "walnut", "pistachio", "hazelnut"}
                )
            ):
                return "ALLERGEN"
    return None


def opened(r, now):
    if not r.get("is_open", True):
        return False
    t = datetime.fromtimestamp(now, ZoneInfo("Asia/Kolkata")).strftime("%H:%M")
    a, b = r["opens"], r["closes"]
    return a <= t < b if a < b else t >= a or t < b


def distance_km(r, p):
    a, b, c, d = map(math.radians, [r["lat"], r["lng"], p["lat"], p["lng"]])
    h = math.sin((a - c) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((b - d) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def eta(r, p, prep):
    return math.ceil(prep + distance_km(r, p) * 60 / 24)


diets = ["nonveg", "eggetarian", "veg", "jain"]


def tighten(p, state):
    return dict(
        p,
        diet=max([p["diet"], state.get("diet", "nonveg")], key=diets.index),
        allergens=sorted(set(p["allergens"] + state.get("allergens", []))),
    )
