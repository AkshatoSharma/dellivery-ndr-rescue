"""Login, logout and the one-click demo."""
import random
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from backend.api.deps import current_user, limit, page, same_origin, set_cookie
from backend.services.agent import REPLY_SECONDS
from backend.services.metrics import LANGUAGES, REASONS
from backend.services.tms import TMSError

router = APIRouter(dependencies=[Depends(same_origin)])
NAMES = ("Rahul Sharma", "Meena Iyer", "Imran Khan", "Pooja Nair", "Arjun Rao", "Kavya Singh")


@router.head("/")
@router.get("/")
def home(request: Request):
    if current_user(request):
        return RedirectResponse("/inbox", 303)
    return page(request, "login.html", demo=request.app.state.settings.demo_login)


@router.post("/login")
def login(request: Request, username: Annotated[str, Form()], password: Annotated[str, Form()]):
    limit(request, "login")
    name = username.strip().lower()
    wrong = request.app.state.throttles["wrong_password"]          # counted per account, so changing the IP does not help
    if wrong.is_full(name):
        raise HTTPException(429, "Too many wrong passwords for this account. Please try again in 15 minutes.")
    if not request.app.state.auth.login(name, password):
        wrong.allow(name)
        return page(request, "login.html", 401, demo=request.app.state.settings.demo_login, error="Wrong username or password.")
    return _signed_in(request, name)


@router.post("/demo-login/{role}")
def demo_login(request: Request, role: str):
    if not request.app.state.settings.demo_login or role not in ("desk", "admin"):
        raise HTTPException(404)
    limit(request, "login")
    return _signed_in(request, role)


@router.post("/logout")
def logout(request: Request):
    request.app.state.auth.close_session(request.cookies.get("session"))
    response = RedirectResponse("/", 303)
    response.delete_cookie("session")
    return response


@router.post("/demo-chat")
def demo_chat(request: Request, reason: Annotated[str, Form()] = "CUSTOMER_NOT_REACHABLE",
              language: Annotated[str, Form()] = "hinglish"):
    """Create a test delivery and open its chat as the customer."""
    if not request.app.state.settings.demo_login:
        raise HTTPException(404)
    chat = request.app.state.store.conversation(create_test_chat(request, reason, language))
    response = RedirectResponse(f"/c/{chat['token']}", 303)
    set_cookie(request, response, "chat", request.app.state.auth.open_session(f"chat:{chat['id']}"), f"/c/{chat['token']}")
    return response


def create_test_chat(request: Request, reason: str, language: str) -> str:
    state = request.app.state
    if reason not in REASONS or language not in LANGUAGES:
        raise HTTPException(422, "Unknown reason or language")
    if not state.settings.tms_api_key:
        raise HTTPException(503, "Set TMS_API_KEY to create test deliveries")
    limit(request, "demo")
    try:
        tms = state.tms_for(state.settings.tms_api_key)
        with tms.time_limit(REPLY_SECONDS):
            awb, new = state.test_orders.get(tms, reason, language, random.choice(NAMES))
            return state.agent.start(state.settings.tms_api_key, awb, source="demo", act_as=None if new else (reason, language))[0]
    except TMSError:
        raise HTTPException(503, "The TMS is not answering right now. Please try again.")


def _signed_in(request: Request, username: str):
    response = RedirectResponse("/inbox", 303)
    set_cookie(request, response, "session", request.app.state.auth.open_session(f"user:{username}"))
    return response
