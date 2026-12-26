"""Shared helpers for the routes."""
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates

from backend.services.language.replies import SLOTS
from backend.services.metrics import LANGUAGES, REASONS
from backend.services.timeline import clock, short_date

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
STATUS = {"new": ("Not contacted", "grey"), "talking": ("Talking", "blue"), "needs_person": ("Needs a person", "red"),
          "with_desk": ("With the desk", "amber"), "booked": ("Booked", "green"), "updated": ("Slot needed", "amber"),
          "returned": ("Returned", "orange"), "closed": ("Closed", "grey"), "opted_out": ("Opted out", "grey")}

templates = Jinja2Templates(directory=FRONTEND / "templates")
templates.env.globals.update(STATUS=STATUS, REASONS=REASONS, LANGUAGES=LANGUAGES, SLOTS=SLOTS["en"])
templates.env.filters.update(clock=clock, short_date=short_date)


class LoginNeeded(Exception):
    pass


def same_origin(request: Request) -> None:
    """Reject form posts that come from another website."""
    if request.method in ("GET", "HEAD"):
        return
    origin = request.headers.get("origin") or request.headers.get("referer") or ""
    if urlparse(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "This request did not come from our own page")


def current_user(request: Request) -> dict | None:
    return request.app.state.auth.user(request.cookies.get("session"))


def desk_user(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise LoginNeeded()
    return user


def admin_user(request: Request) -> dict:
    user = desk_user(request)
    if user["role"] != "admin":
        raise HTTPException(403, "Only an admin can open this page")
    return user


def visitor_ip(request: Request) -> str:
    """On Render, Cloudflare sets this header itself. X-Forwarded-For can be made up by the visitor."""
    trusted = request.headers.get("cf-connecting-ip") if request.app.state.settings.render else None
    return trusted or request.client.host


def limit(request: Request, throttle: str, key: str = "") -> None:
    if not request.app.state.throttles[throttle].allow(key or visitor_ip(request)):
        raise HTTPException(429, "Too many requests. Please wait a little and try again.")


def set_cookie(request: Request, response, name: str, value: str, path: str = "/", hours: int = 12) -> None:
    response.set_cookie(name, value, max_age=hours * 3600, path=path, httponly=True, samesite="lax",
                        secure=request.app.state.settings.cookie_secure)


def page(request: Request, name: str, status: int = 200, **values):
    state = request.app.state
    user = current_user(request)
    if user:
        values.update(
            waiting=state.store.one("SELECT COUNT(*) AS n FROM shipments WHERE status='needs_person' AND source!='eval'")["n"],
            tms_off=not state.settings.tms_api_key, pending=len(state.store.pending_writes()),
            tms_slow=bool(state.settings.tms_api_key) and state.tms_for(state.settings.tms_api_key).is_slow)
    return templates.TemplateResponse(request, name, {"user": user, **values}, status_code=status)
