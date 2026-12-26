"""The customer's web chat, opened through a secret link."""
import hmac
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from backend.api.deps import current_user, limit, page, same_origin, set_cookie
from backend.services.planning import quick_replies
from backend.services.timeline import clock

router = APIRouter(prefix="/c/{token}", dependencies=[Depends(same_origin)])
LINK_DAYS = 7


def find_chat(request: Request, token: str) -> dict:
    chat = request.app.state.store.conversation_by_token(token)
    if not chat or datetime.now(timezone.utc) - datetime.fromisoformat(chat["created_at"]) > timedelta(days=LINK_DAYS):
        raise HTTPException(404, "This chat link has expired")
    return chat


def is_verified(request: Request, chat: dict) -> bool:
    return request.app.state.auth.subject(request.cookies.get("chat")) == f"chat:{chat['id']}" or bool(current_user(request))


def can_write(request: Request, chat: dict) -> bool:
    """Staff may read every chat, but only play the customer in demo chats."""
    is_customer = request.app.state.auth.subject(request.cookies.get("chat")) == f"chat:{chat['id']}"
    return is_customer or (chat["source"] == "demo" and bool(current_user(request)))


def open_chat(request: Request, chat: Annotated[dict, Depends(find_chat)]) -> dict:
    if not is_verified(request, chat):
        raise HTTPException(403, "Please confirm your phone number first")
    return chat


@router.get("")
def show(request: Request, token: str, chat: Annotated[dict, Depends(find_chat)], wrong: int = 0):
    name = "chat.html" if is_verified(request, chat) else "verify.html"
    return page(request, name, token=token, facts=chat["state"]["facts"], wrong=wrong, can_write=can_write(request, chat))


@router.post("/verify")
def verify(request: Request, token: str, chat: Annotated[dict, Depends(find_chat)], digits: Annotated[str, Form(max_length=8)]):
    limit(request, "digits", token)
    phone = request.app.state.store.shipment(chat["awb"])["phone"]
    if len(phone) < 4 or not hmac.compare_digest(digits.strip().encode(), phone[-4:].encode()):
        return RedirectResponse(f"/c/{token}?wrong=1", 303)
    response = RedirectResponse(f"/c/{token}", 303)
    set_cookie(request, response, "chat", request.app.state.auth.open_session(f"chat:{chat['id']}"), f"/c/{token}")
    return response


@router.get("/messages")
def messages(request: Request, chat: Annotated[dict, Depends(open_chat)], after: int = 0):
    view = _view(request, chat["id"], after)
    return view if can_write(request, chat) else {**view, "buttons": []}


@router.post("/messages")
def send(request: Request, chat: Annotated[dict, Depends(open_chat)], text: Annotated[str, Form(max_length=1000)], after: Annotated[int, Form()] = 0):
    if not can_write(request, chat):
        raise HTTPException(403, "Only the customer can write here. Reply from the inbox.")
    limit(request, "chat", chat["id"])
    if text.strip():
        request.app.state.agent.reply(chat["id"], text.strip())
    return _view(request, chat["id"], after)


def _view(request: Request, cid: str, after: int) -> dict:
    state = request.app.state
    st = state.store.conversation(cid)["state"]
    return {"messages": [{"id": m["id"], "sender": m["sender"], "text": m["text"], "time": clock(m["at"])}
                         for m in state.store.messages(cid, after)],
            "buttons": quick_replies(st, state.agent.now()), "closed": st["status"] == "opted_out",
            "online": bool(st["facts"].get("online"))}
