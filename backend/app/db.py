import hashlib
import os
import secrets
import time
from contextlib import contextmanager

from dotenv import load_dotenv
from sqlalchemy import JSON as J
from sqlalchemy import Column as C
from sqlalchemy import Float as F
from sqlalchemy import ForeignKey, Index, MetaData, Table, create_engine, select
from sqlalchemy import Integer as I
from sqlalchemy import String as S

load_dotenv()
url = os.getenv("DATABASE_URL", "sqlite:///twiggy.db").replace(
    "postgresql://", "postgresql+psycopg://", 1
)
engine = create_engine(url, pool_pre_ping=True)
meta = MetaData()


def uid():
    return secrets.token_urlsafe(24)


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


def key():
    return C("id", S, primary_key=True, default=uid)


def owner(pk=False):
    return C("user_id", S, ForeignKey("users.id"), primary_key=pk, nullable=False)


def table(name, *cols):
    return Table(name, meta, *cols)


users = table(
    "users",
    key(),
    C("email", S, unique=True),
    C("password_hash", S),
    C("created_at", F, default=time.time),
)
profiles = table(
    "profiles",
    owner(True),
    C("address", S),
    C("lat", F),
    C("lng", F),
    C("city", S),
    C("diet", S),
    C("allergens", J),
    C("default_budget", I),
)
tokens = table(
    "api_tokens",
    C("token_hash", S, primary_key=True),
    owner(),
    C("expires_at", F),
    C("revoked_at", F),
)
restaurants = table("restaurants", key(), C("data", J, nullable=False))
dishes = table(
    "dishes",
    key(),
    C("restaurant_id", S, ForeignKey("restaurants.id")),
    C("data", J, nullable=False),
)
carts = table("carts", key(), owner(), C("restaurant_id", S), C("version", I, default=0))

Index("active_cart", carts.c.user_id, unique=True)
items = table(
    "cart_items",
    C("cart_id", S, ForeignKey("carts.id"), primary_key=True),
    C("dish_id", S, ForeignKey("dishes.id"), primary_key=True),
    C("quantity", I),
    C("unit_price", I),
)
checks = table(
    "confirmations",
    key(),
    owner(),
    C("cart_id", S),
    C("cart_hash", S),
    C("total", I),
    C("expires_at", F),
    C("used_at", F),
    C("policy", J),
)
orders = table(
    "orders",
    key(),
    owner(),
    C("confirmation_id", S, ForeignKey("confirmations.id"), unique=True),
    C("items", J),
    C("total", I),
    C("address", S),
    C("status", S),
    C("placed_at", F),
    C("eta_minutes", I),
    C("cancelled_at", F),
)
sessions = table("chat_sessions", key(), owner(), C("state", J))
messages = table(
    "chat_messages",
    key(),
    owner(),
    C("session_id", S),
    C("created", F, default=time.time),
    C("data", J),
)
usage = table("usage_logs", key(), owner(), C("session_id", S), C("model", S), C("data", J))


@contextmanager
def write(user=None):
    with engine.begin() as db:
        if engine.dialect.name == "sqlite":
            db.exec_driver_sql("BEGIN IMMEDIATE")
        if user:
            db.execute(select(users.c.id).where(users.c.id == user).with_for_update()).scalar_one()
        yield db
