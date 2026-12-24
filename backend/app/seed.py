import json
from pathlib import Path

from .db import dishes, restaurants, write
from .guardrails import clean

root = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"


def data(name):
    return json.loads((root / f"{name}.json").read_text())


def seed():
    with write() as db:
        for t in [restaurants, dishes]:
            existing = set(db.execute(t.select()).scalars())
            rows = []
            for r in data(t.name):
                if r["id"] in existing:
                    continue
                r.pop("description", None)
                r["name"] = clean(r["name"])
                row = dict(id=r["id"], data=r)
                if t is restaurants:
                    r["cuisine"] = clean(r["cuisine"])
                    r["opens"], r["closes"] = r["open_hours"].split("-")
                else:
                    row["restaurant_id"] = r["restaurant_id"]
                rows.append(row)
            if rows:
                db.execute(t.insert(), rows)
            print(t.name, len(existing) + len(rows))


if __name__ == "__main__":
    seed()
