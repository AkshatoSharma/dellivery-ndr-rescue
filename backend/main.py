"""Builds the app. Run: uvicorn backend.main:app  (one process only: locks and the worker live in memory)"""
import logging
import time
from contextlib import asynccontextmanager
from functools import lru_cache

from anyio import to_thread
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from backend.api import auth, chat, ops
from backend.api import eval as eval_hooks
from backend.api.deps import FRONTEND, LoginNeeded, page
from backend.config import Settings
from backend.db.store import Store
from backend.services.agent import Agent
from backend.services.auth import Auth, Throttle
from backend.services.desk import Desk
from backend.services.llm import LLMReader
from backend.services.planning import ist_now
from backend.services.tms import TMSClient
from backend.services.sandbox import TestOrders
from backend.services.worker import Worker

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "X-Robots-Tag": "noindex"}
log = logging.getLogger("web")
MAX_THREADS = 300      # a chat that waits for the TMS holds a thread; the default 40 let waiting chats freeze the site


def create_app(settings: Settings, tms_for=None, now=ist_now) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    store = Store(settings.db_path)
    tms_for = tms_for or lru_cache(maxsize=64)(lambda key: TMSClient(key, settings.tms_base_url))
    agent = Agent(store, tms_for, LLMReader(settings, store), now, settings.opt_out_scope)
    worker = Worker(settings, store, agent)

    @asynccontextmanager
    async def lifespan(_):
        to_thread.current_default_thread_limiter().total_tokens = MAX_THREADS
        if settings.run_worker:
            worker.start()
        yield
        worker.stop()

    app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    state = app.state
    state.settings, state.store, state.tms_for, state.agent, state.worker = settings, store, tms_for, agent, worker
    state.desk, state.auth = Desk(agent), Auth(store, settings)
    state.test_orders = TestOrders(state.store)
    state.throttles = {"login": Throttle(20, 300), "wrong_password": Throttle(200, 900), "demo": Throttle(20, 3600), "digits": Throttle(5, 900),
                       "chat": Throttle(30, 60), "eval": Throttle(600, 60)}

    app.mount("/static", StaticFiles(directory=FRONTEND / "static"), name="static")
    app.include_router(auth.router)
    app.include_router(ops.router)
    app.include_router(chat.router)
    if settings.eval_hooks:
        app.include_router(eval_hooks.router)

    @app.get("/health")
    def health():
        store.one("SELECT 1 AS x")
        return {"ok": True}

    @app.middleware("http")
    async def headers_and_log(request: Request, call_next):
        started = time.monotonic()
        response = await call_next(request)
        response.headers.update(HEADERS)
        route = getattr(request.scope.get("route"), "path", "-")      # the pattern, never the secret link itself
        if not request.url.path.startswith("/static"):
            log.info("%s %s %s %dms", request.method, route, response.status_code, (time.monotonic() - started) * 1000)
        return response

    @app.exception_handler(LoginNeeded)
    async def go_to_login(request: Request, _):
        return RedirectResponse("/", 303)

    @app.exception_handler(HTTPException)
    async def show_error(request: Request, e: HTTPException):
        if request.url.path.startswith("/api/") or request.url.path.endswith("/messages"):
            return JSONResponse({"detail": e.detail}, e.status_code)
        return page(request, "error.html", e.status_code, code=e.status_code, message=e.detail)

    return app


def __getattr__(name: str):
    """Create the app only when a server asks for it, so tests can build their own."""
    if name == "app":
        globals()["app"] = create_app(Settings.from_env())
        return globals()["app"]
    raise AttributeError(name)
