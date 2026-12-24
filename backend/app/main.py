import inspect
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import create_model

from . import auth, db
from . import mcp_server as tools
from .agent import router
from .commerce import run


@asynccontextmanager
async def lifespan(app):
    async with tools.server.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.url.path
    if path.startswith(("/api", "/mcp")) and path not in (
        "/api/auth/login",
        "/api/auth/signup",
        "/api/eval/token",
    ):
        user = auth.identify(request.headers.get("authorization", ""))
        if not user:
            return JSONResponse(
                {"code": "UNAUTHORIZED", "message": "Invalid token", "suggestion": "Log in again."},
                401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        auth.current.set(user)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(router)


def register(fn):
    schema = create_model(
        fn.__name__ + "Input",
        **{
            k: (p.annotation, ... if p.default is inspect.Parameter.empty else p.default)
            for k, p in inspect.signature(fn).parameters.items()
        },
    )

    def route(body: schema):
        return fn(**dict(body))

    app.post("/api/" + fn.__name__, response_model_exclude_none=True, response_model=tools.Result)(
        route
    )


for name in [
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
]:
    register(getattr(tools, name))


@app.get("/api/orders")
def history():
    with db.engine.connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                db.orders.select()
                .filter_by(user_id=auth.current.get())
                .order_by(db.orders.c.placed_at.desc())
            ).mappings()
        ]


@app.get("/api/cart")
def cart():
    return run(auth.current.get(), "view_cart")


@app.get("/api/orders/{order_id}")
def track(order_id: str):
    return tools.track_order(order_id)


@app.get("/health")
def health():
    return {"ok": True}


app.mount("/", tools.server.streamable_http_app())
