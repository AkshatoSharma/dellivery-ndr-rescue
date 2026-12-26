"""What a person at the ops desk can do in a chat."""
from datetime import date

from backend.services.agent import Agent
from backend.services.planning import fit_date


class DeskError(Exception):
    """Shown to the desk user as it is."""


class Desk:
    def __init__(self, agent: Agent):
        self.agent, self.store = agent, agent.store

    def take_over(self, cid: str, user: str) -> None:
        with self._open(cid) as chat:
            if chat.st["status"] == "opted_out":
                raise DeskError("This customer said STOP. No messages can be sent.")
            chat.st.update(status="ops", desk=user, note=f"With {user}")
            self.store.add_event(chat.awb, cid, "taken_over", by=user)
            self.agent._save(chat)

    def give_back(self, cid: str, user: str) -> None:
        with self._open(cid) as chat:
            if chat.st["status"] != "ops":
                return
            chat.st.update(status="open", desk=None, confused=0, reminded=False, note="")
            if chat.st["awaiting"] != "writing":        # never drop a booking that is still being saved
                finished = "returned" if chat.st.get("returned") else "resolved" if chat.st["booked"] else None
                chat.st.update(status=finished or "open", awaiting=None if finished else "when", plan={}, kept={})
            self.store.stamp(cid, "last_out_at")
            self.store.add_event(chat.awb, cid, "given_back", by=user)
            self.agent._save(chat)

    def say(self, cid: str, user: str, text: str) -> None:
        with self._open(cid) as chat:
            if chat.st["status"] == "opted_out":
                raise DeskError("This customer said STOP. No messages can be sent.")
            if chat.st["status"] != "ops" or not chat.st["desk"]:
                raise DeskError("Take over the chat first.")
            self.store.add_message(cid, "desk", text)
            self.store.stamp(cid, "last_out_at")
            self.store.stamp(cid, "first_message_at", first_only=True)
            self.store.add_event(chat.awb, cid, "desk_message", by=user)

    def book(self, cid: str, user: str, day: str, slot: str) -> None:
        fitted, problem = fit_date(date.fromisoformat(day), slot, self.agent.now())
        if problem or date.fromisoformat(day) < self.agent.now().date():
            raise DeskError(f"That slot cannot be booked. The nearest one is {fitted:%a %d %b}, {slot}.")
        self._act(cid, user, {"day": day, "slot": slot})

    def return_to_seller(self, cid: str, user: str) -> None:
        self._act(cid, user, {"rto": f"Return confirmed by the desk ({user})"})

    def _act(self, cid: str, user: str, plan: dict) -> None:
        with self._open(cid) as chat:
            if chat.st["status"] == "opted_out" and "day" in plan:
                raise DeskError("The TMS does not accept a new slot after STOP.")
            if chat.st["awaiting"] == "writing":
                raise DeskError("A change is still being saved. Try again in a minute.")
            chat.st.update(plan=plan, decision=chat.st["decision"] + 1)
            self.store.add_event(chat.awb, cid, "desk_action", by=user, action="rto" if "rto" in plan else "reattempt")
            with chat.tms.time_limit(20):
                self.agent._send(chat, self.agent._run_plan(chat, by=user))

    def _open(self, cid: str):
        return _LockedChat(self.agent, cid)


class _LockedChat:
    """Load a chat while holding its lock."""

    def __init__(self, agent: Agent, cid: str):
        self.agent, self.cid = agent, cid

    def __enter__(self):
        row = self.agent.store.conversation(self.cid)
        self.lock = self.agent.lock(row["awb"])
        self.lock.acquire()
        return self.agent.load(self.cid)

    def __exit__(self, *_):
        self.lock.release()
