"""Carry out a confirmed plan. Each write is saved before it is sent and can be retried safely."""
from backend.services.language.replies import SLOTS, say
from backend.services.planning import plan_actions, show_day
from backend.services.tms import TMSClient, TMSError, TMSRejected, TMSUnavailable

MAX_ROUNDS = 5
DONE = "done"
WAITING = "waiting"


class PlanFailed(Exception):
    def __init__(self, action: str, code: str):
        super().__init__(f"{action}: {code}")
        self.action, self.code = action, code


class PlanWriter:
    def __init__(self, store):
        self.store = store

    def run(self, tms: TMSClient, cid: str, awb: str, st: dict, by: str = "customer") -> tuple[str, list[str]]:
        """Finish every step of st["plan"]. Finished steps are removed, so running again is safe."""
        plan, texts, decision = st["plan"], [], f"{cid}:{st['decision']}"
        for action in plan_actions(plan):
            rounds = self.store.begin_write(cid, awb, action, decision)
            self.store.save_state(cid, st)
            try:
                ship = self._send(tms, awb, action, plan, decision)
            except TMSUnavailable:
                if rounds >= MAX_ROUNDS:
                    self.store.end_write(action, decision, "failed")
                    raise PlanFailed(action, "TMS_DOWN")
                self.store.add_event(awb, cid, "write_waiting", action=action, round=rounds)
                return WAITING, texts
            except TMSError as e:
                code = e.code if isinstance(e, TMSRejected) else "MISMATCH"
                self.store.end_write(action, decision, "failed")
                self.store.add_event(awb, cid, "write_rejected", action=action, code=code)
                raise PlanFailed(action, code)
            texts.append(self._settle(cid, awb, st, action, ship, by))
            self.store.end_write(action, decision, "done")
        return DONE, texts

    @staticmethod
    def _send(tms: TMSClient, awb: str, action: str, plan: dict, decision: str) -> dict:
        if action == "address":
            a = plan["address"]
            return tms.update_address(awb, a["line1"], a.get("landmark", ""), a["city"], a["pincode"], decision)
        if action == "prepaid":
            return tms.switch_to_prepaid(awb, decision)
        if action == "reattempt":
            return tms.reattempt(awb, plan["day"], plan["slot"], decision, note="Confirmed on chat")
        if action == "rto":
            return tms.mark_rto(awb, plan["rto"], decision)
        return tms.opt_out(awb, decision)

    def _settle(self, cid: str, awb: str, st: dict, action: str, ship: dict, by: str) -> str:
        """Update our own records after a successful write and return what to tell the customer."""
        plan, lang, detail, text = st["plan"], st["lang"], {}, ""
        if action == "address":
            st["address"] = ship["address"]
            del plan["address"]
            text = say("done_address", lang)
        elif action == "prepaid":
            del plan["prepaid"]
            text = say("done_prepaid", lang, link=ship.get("payment_link") or "")
        elif action == "reattempt":
            detail = {"day": plan["day"], "slot": plan["slot"]}
            text = say("done_slot", lang, day=show_day(plan, lang), slot=SLOTS[lang][plan["slot"]])
            st["booked"] = {"day": plan.pop("day"), "slot": plan.pop("slot")}
            self.store.stamp(cid, "booked_at")
        elif action == "rto":
            del plan["rto"]
            st["booked"] = None
            self.store.clear_booking(cid)
            text = say("done_rto", lang)
        else:
            del plan["opt_out"]
        if action != "opt_out":
            self.store.stamp(cid, "resolved_at", first_only=True)
        self.store.add_event(awb, cid, "write_done", action=action, by=by, decision=st["decision"], **detail)
        return text
