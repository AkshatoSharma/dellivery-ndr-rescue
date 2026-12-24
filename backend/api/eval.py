"""The two test hooks. No login on purpose: the automated tests call them directly."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.api.deps import limit
from backend.services.tms import TMSError, TMSRejected

router = APIRouter(prefix="/api/eval/conversations")


class StartBody(BaseModel):
    awb: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    tms_api_key: str = Field(min_length=1, max_length=512)


class MessageBody(BaseModel):
    text: str = Field(max_length=2000)


@router.post("")
def start(body: StartBody, request: Request):
    limit(request, "eval")
    try:
        started = request.app.state.agent.start(body.tms_api_key, body.awb, source="eval")
    except TMSRejected as e:
        raise HTTPException(401 if e.status == 401 else 404, e.code)
    except TMSError:
        raise HTTPException(503, "The TMS is not answering, try again")
    if started is None:
        raise HTTPException(404, "No NDR for this awb")
    return {"conversation_id": started[0], "messages": [{"text": t} for t in started[1]]}


@router.post("/{conversation_id}/messages")
def message(conversation_id: str, body: MessageBody, request: Request):
    limit(request, "eval")
    row = request.app.state.store.conversation(conversation_id)
    if row is None or row["source"] != "eval":
        raise HTTPException(404, "No such conversation")
    return {"messages": [{"text": t} for t in request.app.state.agent.reply(conversation_id, body.text)]}
