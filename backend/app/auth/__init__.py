import time
from collections import defaultdict, deque
from contextvars import ContextVar
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import db as m

current: ContextVar[str] = ContextVar("user")
router = APIRouter(prefix="/api")
hasher = PasswordHasher()
Diet = Literal["veg", "nonveg", "jain", "eggetarian"]


class TestProfile(BaseModel):
    diet: Diet
    allergens: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(max_length=40)
    city: str
    budget: int | None = Field(default=None, ge=0)


class Profile(TestProfile):
    address: str = Field(min_length=3, max_length=400)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    default_budget: int | None = Field(default=None, ge=0)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Signup(Login):
    profile: Profile


def profile(db, p):
    rows = [
        r
        for r in db.execute(select(m.restaurants.c.data)).scalars()
        if r["city"].lower() == p.city.strip().lower()
    ]
    if not rows:
        raise HTTPException(422, "Unknown city. Check the six supported cities and database seed.")

    def coord(k):
        return (
            getattr(p, k, None)
            if getattr(p, k, None) is not None
            else sum(r[k] for r in rows) / len(rows)
        )

    return dict(
        city=rows[0]["city"],
        address=getattr(p, "address", rows[0]["city"] + " centre"),
        diet=p.diet,
        allergens=p.allergens,
        lat=coord("lat"),
        lng=coord("lng"),
        default_budget=p.budget if p.budget is not None else getattr(p, "default_budget", None),
    )


def issue(db, user, seconds=86400):
    raw = m.uid()
    db.execute(
        m.tokens.insert().values(
            token_hash=m.digest(raw), user_id=user, expires_at=time.time() + seconds
        )
    )
    return {"token": raw}


def identify(header):
    scheme, _, raw = header.partition(" ")
    if scheme.lower() != "bearer":
        return None
    with m.engine.connect() as db:
        return db.scalar(
            select(m.tokens.c.user_id)
            .filter_by(token_hash=m.digest(raw), revoked_at=None)
            .where(m.tokens.c.expires_at > time.time())
        )


def create(p, email=None, password=None):
    user = m.uid()
    hashed = hasher.hash(password) if password else None
    try:
        with m.write() as db:
            db.execute(m.users.insert().values(id=user, email=email, password_hash=hashed))
            db.execute(m.profiles.insert().values(user_id=user, **profile(db, p)))
            db.execute(m.carts.insert().values(user_id=user))
            return issue(db, user)
    except IntegrityError:
        raise HTTPException(409, "Email in use")


limits: defaultdict[str, deque[float]] = defaultdict(deque)


@router.post("/eval/token")
async def evaluate(p: TestProfile, request: Request):
    q = limits[request.client.host if request.client else "local"]
    while q and q[0] < time.time() - 60:
        q.popleft()
    if len(q) >= 120:
        raise HTTPException(429, "Please retry later")
    q.append(time.time())
    return create(p)


@router.post("/auth/signup")
def signup(data: Signup):
    return create(data.profile, data.email.lower(), data.password)


@router.post("/auth/login")
def login(data: Login):
    with m.engine.connect() as db:
        r = db.execute(m.users.select().filter_by(email=data.email.lower())).first()
    try:
        if r and hasher.verify(r.password_hash, data.password):
            with m.write() as db:
                return issue(db, r.id)
    except VerifyMismatchError:
        pass
    raise HTTPException(401, "Invalid credentials")


@router.post("/tokens")
def mint():
    with m.write() as db:
        return issue(db, current.get(), 2592000)


@router.get("/profile")
def read():
    with m.engine.connect() as db:
        return dict(
            db.execute(m.profiles.select().filter_by(user_id=current.get())).mappings().one()
        )


@router.put("/profile")
def update(data: Profile):
    with m.write(current.get()) as db:
        db.execute(m.profiles.update().filter_by(user_id=current.get()).values(**profile(db, data)))
    return read()
