"""Pages and actions for the ops desk."""
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from backend.api.auth import create_test_chat
from backend.api.deps import admin_user, desk_user, page, same_origin
from backend.services import metrics
from backend.services.desk import DeskError
from backend.services.planning import SLOT_ENDS, hide_house_number
from backend.services.timeline import readable
from backend.services.tms import TMSError

router = APIRouter(dependencies=[Depends(same_origin), Depends(desk_user)])
PAGE_SIZE = 25
TABS = {"needs": "status IN ('needs_person','with_desk')", "talking": "status='talking'", "all": "status!='new'"}
URGENT = "ORDER BY status='needs_person' DESC, status='with_desk' DESC, status='talking' DESC, cod DESC, status_at LIMIT 50"
LAST_MESSAGE = "(SELECT text FROM messages m WHERE m.conversation_id=shipments.conversation_id ORDER BY id DESC LIMIT 1) AS last_text"


@router.get("/inbox")
@router.get("/inbox/{awb}")
def inbox(request: Request, awb: str = "", tab: str = "", error: str = ""):
    store = request.app.state.store
    counts = {name: store.one(f"SELECT COUNT(*) AS n FROM shipments WHERE {rule} AND source!='eval'")["n"] for name, rule in TABS.items()}
    tab = tab if tab in TABS else ("needs" if counts["needs"] else "all")
    queue = store.query(f"SELECT *, {LAST_MESSAGE} FROM shipments WHERE {TABS[tab]} AND source!='eval' {URGENT}")
    shipment = store.shipment(awb or (queue[0]["awb"] if queue else ""))
    if awb and not shipment:
        raise HTTPException(404, "No such shipment")
    chat = store.conversation(shipment["conversation_id"]) if shipment and shipment["conversation_id"] else None
    now = request.app.state.agent.now()
    days = [now.date() + timedelta(days=i) for i in range(4)]
    return page(request, "inbox.html", tab=tab, counts=counts, queue=queue, shipment=shipment, chat=chat, error=error[:200],
                address=_masked_address(chat), messages=store.messages(chat["id"]) if chat else [],
                timeline=readable(store.events(shipment["awb"])) if shipment else [],
                days=[d for d in days if d.weekday() != 6], slot_ends=SLOT_ENDS)


@router.post("/inbox/{awb}/{action}")
def act(request: Request, awb: str, action: str, user: Annotated[dict, Depends(desk_user)],
        text: Annotated[str, Form(max_length=1000)] = "", day: Annotated[str, Form()] = "", slot: Annotated[str, Form()] = "",
        sure: Annotated[str, Form()] = ""):
    state = request.app.state
    shipment = state.store.shipment(awb)
    if not shipment:
        raise HTTPException(404, "No such shipment")
    cid, name, desk, error = shipment["conversation_id"], user["username"], state.desk, ""
    try:
        if action == "start" and not cid:
            state.agent.start(state.settings.tms_api_key, awb, source=shipment["source"])
        elif not cid:
            raise DeskError("Start the chat first.")
        elif action == "take-over":
            desk.take_over(cid, name)
        elif action == "give-back":
            desk.give_back(cid, name)
        elif action == "say" and text.strip():
            desk.say(cid, name, text.strip())
        elif action == "book" and day and slot in SLOT_ENDS:
            desk.book(cid, name, day, slot)
        elif action == "return" and sure == "yes":
            desk.return_to_seller(cid, name)
        else:
            raise DeskError("Nothing was changed.")
    except DeskError as e:
        error = str(e)
    except ValueError:
        error = "That date is not valid."
    except TMSError:
        error = "The TMS is not answering. Please try again."
    return RedirectResponse(f"/inbox/{awb}" + (f"?{urlencode({'error': error})}" if error else ""), 303)


@router.post("/test-ndr")
def test_ndr(request: Request, reason: Annotated[str, Form()], language: Annotated[str, Form()]):
    cid = create_test_chat(request, reason, language)
    return RedirectResponse(f"/inbox/{request.app.state.store.conversation(cid)['awb']}", 303)


@router.get("/shipments")
def shipments(request: Request, status: str = "", reason: str = "", brand: str = "", language: str = "", awb: str = "",
              tests: str = "", p: int = 1):
    store, where, args = request.app.state.store, ["source='eval'" if tests else "source!='eval'"], []
    for column, value in (("status", status), ("reason", reason), ("brand", brand), ("language", language)):
        if value:
            where.append(f"{column}=?")
            args.append(value)
    if awb:
        where.append("awb LIKE ?")
        args.append(f"%{awb.strip()}%")
    rule = " AND ".join(where)
    total = store.one(f"SELECT COUNT(*) AS n FROM shipments WHERE {rule}", *args)["n"]
    pages = max(1, -(-total // PAGE_SIZE))
    p = min(max(p, 1), pages)
    rows = store.query(f"SELECT * FROM shipments WHERE {rule} ORDER BY status='needs_person' DESC, status!='new' DESC, "
                       "attempted_at DESC LIMIT ? OFFSET ?", *args, PAGE_SIZE, (p - 1) * PAGE_SIZE)
    chosen = {"status": status, "reason": reason, "brand": brand, "language": language, "awb": awb, "tests": tests}
    return page(request, "shipments.html", rows=rows, total=total, p=p, pages=pages, chosen=chosen,
                query=urlencode({k: v for k, v in chosen.items() if v}), size=PAGE_SIZE,
                brands=[r["brand"] for r in store.query("SELECT DISTINCT brand FROM shipments ORDER BY brand")])


@router.get("/metrics")
def metrics_page(request: Request, _: Annotated[dict, Depends(admin_user)], live: str = ""):
    state = request.app.state
    return page(request, "metrics.html", live=bool(live), m=metrics.build(state.store, state.settings, not live, state.agent.now()))


@router.get("/brands")
def brands(request: Request, _: Annotated[dict, Depends(admin_user)], saved: str = ""):
    store = request.app.state.store
    names = [r["brand"] for r in store.query("SELECT DISTINCT brand FROM shipments WHERE source!='eval' ORDER BY brand")]
    return page(request, "brands.html", saved=saved, brands=[{"name": n, **store.brand(n)} for n in names],
                actions={"reattempt": "Book a new slot", "address": "Change address", "prepaid": "Switch to online payment",
                         "rto": "Return to seller"})


@router.post("/brands")
def save_brand(request: Request, _: Annotated[dict, Depends(admin_user)], name: Annotated[str, Form(max_length=80)],
               tone: Annotated[str, Form()], actions: Annotated[list[str], Form()] = [], languages: Annotated[list[str], Form()] = []):
    actions = [a for a in ("reattempt", "address", "prepaid", "rto") if a in actions]
    languages = [x for x in ("en", "hinglish", "hi", "ta") if x in languages] or ["en"]
    request.app.state.store.save_brand(name, {"tone": "formal" if tone == "formal" else "friendly", "actions": actions, "languages": languages})
    return RedirectResponse(f"/brands?{urlencode({'saved': name})}", 303)


def _masked_address(chat: dict | None) -> str:
    if not chat:
        return ""
    a = chat["state"]["address"]
    return ", ".join(x for x in (hide_house_number(a["line1"]), a.get("landmark"), a["city"], a["pincode"][:3] + "***") if x)
