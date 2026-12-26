"""The conversation agent: decides what to ask, and writes only after the customer confirms.

status:   open | resolved | returned | closed | opted_out | ops
awaiting: when | address | city | pincode | prepaid | choice | confirm | confirm_rto | writing
"""
import hashlib
import re
import threading
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from backend.db.store import DEFAULT_BRAND
from backend.services.language.parser import Signals, understand
from backend.services.language.replies import say
from backend.services.masking import is_private, mask
from backend.services.merge import merge
from backend.services.planning import ask_address, PIN_CITY, fit_date, ist_now, plan_actions, question
from backend.services.tms import TMSClient, TMSError
from backend.services.writer import WAITING, PlanFailed, PlanWriter

MAX_CONFUSED = 3
REPLY_SECONDS = 20
WORKER_SECONDS = 70       # long enough to outlast one full TMS minute
EVAL_START_SECONDS = 180  # many test chats may open at once on one key
EVAL_SECONDS = 90         # the test hooks must answer after the write is done, even across a full TMS minute
FIRST_QUESTION = {"CUSTOMER_NOT_REACHABLE": "when", "FUTURE_DELIVERY_REQUESTED": "when",
                  "ADDRESS_ISSUE": "address", "COD_NOT_READY": "prepaid", "CUSTOMER_REFUSED": "choice"}
SHIPMENT_STATUS = {"open": "talking", "returned": "returned", "closed": "closed", "opted_out": "opted_out"}


@dataclass
class Chat:
    cid: str
    awb: str
    source: str
    st: dict
    tms: TMSClient


class Agent:
    def __init__(self, store, tms_for, reader=None, now=ist_now, opt_out_scope: str = "awb"):
        self.store, self.tms_for, self.reader, self.now = store, tms_for, reader, now
        self.opt_out_scope = opt_out_scope
        self.writer = PlanWriter(store, now)
        self._locks: dict[str, threading.RLock] = defaultdict(threading.RLock)

    def lock(self, awb: str) -> threading.RLock:
        return self._locks[awb]

    def load(self, cid: str) -> Chat:
        row = self.store.conversation(cid)
        return Chat(cid, row["awb"], row["source"], row["state"], self.tms_for(row["tms_key"]))

    # ---- entry points

    def start(self, tms_key: str, awb: str, source: str = "live", greet: bool = True, act_as: tuple | None = None) -> tuple[str, list[str]] | None:
        tms = self.tms_for(tms_key)
        with self.lock(awb), tms.time_limit(EVAL_START_SECONDS if source == "eval" else REPLY_SECONDS):
            ndr = tms.get_ndr(awb)
            if ndr is None:
                return None
            if act_as:                                    # a demo on an older test order: use the visitor's choices
                ndr = {**ndr, "reason_code": act_as[0], "customer": {**ndr["customer"], "preferred_language": act_as[1]}}
            ship = tms.get_shipment(awb)
            self.store.add_shipment(ndr, source)
            lang, reason = ndr["customer"].get("preferred_language"), ndr["reason_code"]
            brand = self._brand(ndr["brand"], source)
            known = lang in brand["languages"]
            silent = ship["opted_out"] or self.store.is_opted_out(self._scope(awb, tms_key, ndr["customer"].get("phone")))
            st = {"status": "opted_out" if silent else "open", "reason": reason,
                  "lang": lang if known else brand["languages"][0], "lang_known": known,
                  "awaiting": FIRST_QUESTION.get(reason, "when"), "plan": {}, "decision": 0, "confused": 0,
                  "reminded": False, "asked_address": False, "booked": None, "note": "", "desk": None,
                  "address": ship["address"],
                  "facts": {"name": (ndr["customer"].get("name") or "").split(" ")[0], "brand": ndr["brand"],
                            "item": (ndr.get("items") or [{"name": "parcel"}])[0]["name"], "amount": ndr["cod_amount"]}}
            cid = self.store.create_conversation(awb, tms_key, source, st)
            chat = Chat(cid, awb, source, st, tms)
            self.store.add_event(awb, cid, "chat_started", reason=reason)
            if silent or not greet:
                self._save(chat)
                return cid, []
            key = "open_" + (reason if reason in FIRST_QUESTION else "CUSTOMER_NOT_REACHABLE")
            texts = [say(key, x, hello=say("hello_" + brand["tone"], x, **st["facts"]), **st["facts"]) + " "
                     + say("stop_hint", x) for x in self._greeting_languages(st, brand)]
            return cid, self._send(chat, ["\n\n".join(texts)])

    def reply(self, cid: str, text: str) -> list[str]:
        """Handle one customer message and return the agent's answers."""
        with self.lock(self.store.conversation(cid)["awb"]):
            chat = self.load(cid)
            st = chat.st
            self.store.add_message(cid, "customer", text)
            self.store.stamp(cid, "last_in_at")
            if st["status"] == "opted_out":
                return []
            signals = self._read(chat, text)
            with chat.tms.time_limit(EVAL_SECONDS if chat.source == "eval" else REPLY_SECONDS):
                return self._send(chat, self._decide(chat, signals, text))

    def remind(self, cid: str) -> list[str]:
        """For a silent customer: one reminder, then the desk."""
        with self.lock(self.store.conversation(cid)["awb"]):
            chat = self.load(cid)
            st = chat.st
            waiting = st["status"] == "open" or (st["status"] == "resolved" and not st["booked"])
            if not waiting or st["awaiting"] == "writing":
                return []
            if st["reminded"]:
                self._to_desk(chat, "No reply after one reminder")
                return self._send(chat, [])
            st["reminded"] = True
            brand = self._brand(st["facts"]["brand"], chat.source)
            self.store.add_event(chat.awb, cid, "reminder_sent")
            return self._send(chat, ["\n\n".join(say("reminder", x, **st["facts"]) + " " + question(st, x)
                                                 for x in self._greeting_languages(st, brand))])

    def resume(self, cid: str) -> list[str]:
        """Retry a confirmed write that the TMS did not accept in time."""
        with self.lock(self.store.conversation(cid)["awb"]):
            chat = self.load(cid)
            if chat.st["awaiting"] != "writing":
                return []
            with chat.tms.time_limit(WORKER_SECONDS):
                return self._send(chat, self._run_plan(chat, retry=True))

    # ---- understanding

    def _read(self, chat: Chat, text: str) -> Signals:
        st = chat.st
        expecting = st["awaiting"] if st["awaiting"] in ("address", "pincode") else None
        if st["awaiting"] == "confirm" and "address" in st["plan"]:
            expecting = "address"
        s = understand(text, self.now().date(), expecting)
        rules, meaning = s.trace(), None
        if self.reader and self.reader.enabled and st["status"] != "ops" and self._needs_llm(s, text, expecting) \
                and not is_private(text, (st["facts"]["name"], st["facts"]["brand"], st["facts"]["item"])):
            meaning = self.reader.classify(chat.cid, mask(text, st["facts"]["name"]), st["awaiting"] or "nothing")
        note = merge(s, meaning)
        self.store.add_event(chat.awb, chat.cid, "understood", rules=rules, llm=meaning.intent if meaning else None, note=note)
        languages = self._brand(st["facts"]["brand"], chat.source)["languages"]
        if s.lang in languages:
            st["lang"], st["lang_known"] = s.lang, True
        return s

    @staticmethod
    def _needs_llm(s: Signals, text: str, expecting: str | None) -> bool:
        if s.opt_out or expecting or s.pincode or s.line1 or s.landmark or s.threat or s.distress or s.adult:
            return False
        return not ((s.yes or s.no or s.thanks) and len(text.split()) <= 3)

    # ---- deciding

    def _decide(self, chat: Chat, s: Signals, text: str) -> list[str]:
        st, lang = chat.st, chat.st["lang"]
        if s.distress or s.threat:
            return self._urgent(chat, s)
        if s.opt_out:
            return self._opt_out(chat)
        if st["status"] == "ops":
            return []
        if st["awaiting"] == "writing":
            return self._run_plan(chat)
        if st["status"] == "returned":
            return [say("welcome", lang)] if s.thanks or s.yes else self._to_desk(chat, "Wrote again after the return was confirmed")
        if s.conflict:
            self._set_aside(st)
            st.update(status="open", awaiting="choice")
            return [question(st, lang)]

        useful = s.day or s.slot or s.pincode or s.line1 or s.landmark or s.prepaid or s.refuse
        if s.adult and not useful:
            st["adult"] = st.get("adult", 0) + 1
            if st["adult"] == 1:
                return [say("redirect", lang, **st["facts"]) + " " + question(st, lang)]
            s.abuse = True
        if s.abuse and not useful and not s.yes and not s.discount:
            st.update(status="closed", awaiting=None, plan={}, note="Closed politely")
            return [say("close", lang)]
        if s.human or s.already_paid:
            return self._to_desk(chat, "Asked for a person" if s.human else "Says already paid")

        first, moved_on = [], False
        if s.discount:
            first = [say("no_promise", lang)]
            s.yes = s.prepaid = False                   # "yes, if you give 10% off" is not a yes
            if not (s.day or s.slot or s.refuse):
                if st["awaiting"] == "confirm":
                    return [first[0] + " " + question(st, lang)]
                self._set_aside(st)
                st.update(status="open", awaiting="choice")
                return [first[0] + " " + say("redeliver_or_return", lang)]

        if st["awaiting"] == "confirm_rto":
            if s.unsure and not (s.no or s.want or s.day or s.slot or s.prepaid or s.line1 or s.pincode):
                return first + self._not_yet(chat)
            if s.refuse or (s.yes and not (s.want or s.day or s.slot or s.prepaid or s.cash)):
                st["plan"] = {"rto": "Customer refused, confirmed on chat"}
                return first + self._confirmed(chat)
            if not (s.no or s.want or s.day or s.slot or s.prepaid or s.line1 or s.pincode):
                return first + self._unclear(chat, s)
            st["awaiting"], moved_on = "when", True
            st["plan"] = st.pop("kept", {})
        elif s.refuse or s.maybe_refuse or (st["awaiting"] == "confirm" and s.back and not s.want and not s.no) or (st["awaiting"] == "choice" and (s.back or s.no) and not s.want):
            if "rto" not in self._brand(st["facts"]["brand"], chat.source)["actions"]:
                return first + self._to_desk(chat, "Wants a return, which this brand handles itself")
            self._set_aside(st)
            st.update(status="open", awaiting="confirm_rto")
            return first + [say("confirm_rto", lang)]

        typed = st["plan"].get("address", {})
        if s.line1 and not s.pincode and re.search(r"\d", typed.get("line1", "")) and not typed.get("on_file") \
                and not re.search(r"\d", s.line1):         # one part of the address, such as only the road name
            s.line1 = None
            if not s.landmark:
                st["awaiting"] = "address"
                return first + self._count(chat, say("ask_address", lang))

        changed = self._collect(st, s, text)
        if s.fix_address and "address" not in st["plan"] and not s.landmark:
            again = st["awaiting"] == "address" and not changed
            st.update(awaiting="address", asked_address=True)
            self._fit(st["plan"])
            return first + (self._count(chat, ask_address(st, lang)) if again else [ask_address(st, lang)])
        if changed and not st["plan"]:                    # cash again: nothing is left to confirm
            st.update(status="open", awaiting="when", confused=0)
            return first + [question(st, lang)]
        if not changed and st["awaiting"] in ("when", "address") and (s.yes or s.skip) and self._complete(st["plan"]):
            return first + self._next_step(chat)          # "no" and then "it's fine": show the plan again
        if st["awaiting"] == "confirm" and not changed:
            if s.skip and "address" in st["plan"] and "landmark" not in st["plan"]["address"]:
                st["plan"]["address"]["landmark"] = ""
                return first + [question(st, lang)]
            if s.yes or (s.address_ok and not s.no and set(st["plan"]) == {"address"} and "?" not in text):
                return first + self._confirmed(chat)
            if s.unsure and not s.info:
                return first + self._not_yet(chat)
            if s.no or s.change:
                st["awaiting"] = "address" if "address" in st["plan"] else "when"
                return first + [say("what_change", lang)]
            return first + self._unclear(chat, s)
        if changed:
            st["status"], st["confused"] = "open", 0
            return first + self._next_step(chat)
        if st["status"] in ("resolved", "closed"):
            if s.thanks or s.yes:
                return [say("welcome", lang)]
            if st["status"] == "closed":
                return self._to_desk(chat, "Wrote again after closing")
        if (st["awaiting"] == "prepaid" and s.no) or (st["awaiting"] == "choice" and s.want):
            st.update(awaiting="when", confused=0, plan=st["plan"] or st.pop("kept", {}))
            return first + (self._next_step(chat) if st["plan"] else [question(st, lang)])
        if moved_on:
            st["confused"] = 0
            if st["plan"]:                                # the plan from before we asked about a return
                return first + self._next_step(chat)
            return first + [question(st, lang)]
        if s.yes or s.want or s.address_word or s.unsure or s.cash or s.change:
            if s.address_word and not s.address_ok:
                st["awaiting"] = "address"
            return first + self._count(chat, question(st, lang))
        return first + self._unclear(chat, s)

    @staticmethod
    def _set_aside(st: dict) -> None:
        """Keep the plan while we ask "deliver or return?", in case the customer still wants it."""
        if st["plan"]:
            st["kept"], st["plan"] = st["plan"], {}

    def _count(self, chat: Chat, reply: str) -> list[str]:
        """Ask again, but the third message in a row that brings nothing new goes to the desk."""
        chat.st["confused"] += 1
        if chat.st["confused"] >= MAX_CONFUSED:
            return self._to_desk(chat, "Could not understand the customer")
        return [reply]

    def _not_yet(self, chat: Chat) -> list[str]:
        return self._count(chat, say("take_time", chat.st["lang"]))

    @staticmethod
    def _complete(plan: dict) -> bool:
        address = plan.get("address", {"line1": "", "pincode": "", "city": ""})
        return bool(plan) and ("day" in plan) == ("slot" in plan) and {"line1", "pincode", "city"} <= set(address)

    @staticmethod
    def _collect(st: dict, s: Signals, text: str) -> bool:
        """Copy new details into the plan. True if something changed."""
        plan, before = st["plan"], repr(st["plan"])
        given = {k: getattr(s, k) for k in ("line1", "landmark", "pincode", "city") if getattr(s, k)}
        silent = not (given or s.day or s.slot or s.prepaid or s.yes or s.no or s.unsure or s.skip or s.info or s.thanks or s.want or "?" in text)
        if s.place and silent and st["awaiting"] == "confirm" and "address" in plan and "landmark" not in plan["address"] and len(text.split()) <= 5:
            given = {"landmark": text.strip(" .!")}
        if st["awaiting"] == "city" and silent and len(text.split()) <= 3 and not re.search(r"\d", text):
            given = {"city": text.strip(" .!")}
        line = plan.get("address", {}).get("line1")
        if s.house and line and not plan["address"].get("on_file"):
            new, old = s.house
            target = rf"\b{re.escape(old)}\b" if old and re.search(rf"\b{re.escape(old)}\b", line, re.I) else r"(?:\b[A-Za-z]-?)?\d+[A-Za-z]?(?:/\d+)?"
            fixed = re.sub(target, new, line, count=1, flags=re.I)
            given = {"line1": fixed if re.search(r"\d", line) else f"{new}, {line}"}
        if given:
            address = plan.setdefault("address", {})
            address.update(given)
            if "line1" in given:
                address.pop("on_file", None)
        if s.cash and not s.prepaid:
            plan.pop("prepaid", None)
        if s.prepaid or (st["awaiting"] == "prepaid" and s.yes and not (s.day or s.slot)):
            plan["prepaid"] = True
        if s.day:
            plan["day"] = s.day.isoformat()
        if s.slot:
            plan["slot"] = s.slot
        if st["booked"] and ("day" in plan) != ("slot" in plan):      # "change it to morning" keeps the day
            plan.setdefault("day", st["booked"]["day"])
            plan.setdefault("slot", st["booked"]["slot"])
        address_is_fine = s.address_ok and st["reason"] == "ADDRESS_ISSUE" and not given
        if address_is_fine:
            st["asked_address"] = True
            if not plan:
                st["awaiting"] = "when"
        return repr(plan) != before or bool(address_is_fine and plan and st["awaiting"] != "confirm")

    def _next_step(self, chat: Chat) -> list[str]:
        """Ask for the first missing detail, or ask the customer to confirm the whole plan."""
        st, plan, lang = chat.st, chat.st["plan"], chat.st["lang"]
        allowed = self._brand(st["facts"]["brand"], chat.source)["actions"]
        wanted = [("address", "address"), ("prepaid", "prepaid"), ("day", "reattempt"), ("slot", "reattempt")]
        if any(key in plan and action not in allowed for key, action in wanted):
            return self._to_desk(chat, "Asked for something this brand does not allow on chat")

        address = plan.get("address")
        if address is None and st["reason"] == "ADDRESS_ISSUE" and not st["asked_address"]:
            self._fit(plan)
            st["asked_address"], st["awaiting"] = True, "address"     # a new slot alone would fail again
            return [ask_address(st, lang)]
        if address is not None:
            st["asked_address"] = True
            problem = self._check_pincode(chat, address)
            if problem:
                st["awaiting"] = "pincode"
                return [problem]
            if "line1" not in address:
                address.update(line1=st["address"]["line1"], on_file=True)
            area = address["pincode"][:3]
            if "city" not in address:
                known = st["address"]["city"] if area == st["address"]["pincode"][:3] else PIN_CITY.get(area)
                if not known:
                    st["awaiting"] = "city"
                    return [say("ask_city", lang)]
                address["city"] = known

        note = self._fit(plan)
        st["awaiting"] = "when" if ("day" in plan) != ("slot" in plan) else "confirm"
        return [" ".join(([say(note, lang)] if note else []) + [question(st, lang)])]

    def _fit(self, plan: dict) -> str | None:
        """Move the day to one we can book. Returns the reason, if we had to."""
        if "day" not in plan:
            return None
        day, note = fit_date(date.fromisoformat(plan["day"]), plan.get("slot", "evening"), self.now())
        plan["day"] = day.isoformat()
        return note

    @staticmethod
    def _check_pincode(chat: Chat, address: dict) -> str | None:
        pin, lang = address.get("pincode"), chat.st["lang"]
        if not pin:
            return say("ask_pincode", lang)
        if pin == chat.st.get("pin_ok"):
            return None
        valid = re.fullmatch(r"[1-9]\d{5}", pin) is not None
        try:
            served = valid and chat.tms.is_serviceable(pin)
        except TMSError:
            served = True                               # the address write checks it again
        if served:
            chat.st["pin_ok"] = pin
            return None
        del address["pincode"]
        return say("unserved_pincode" if valid else "bad_pincode", lang, pin=pin)

    # ---- acting

    def _confirmed(self, chat: Chat) -> list[str]:
        plan = chat.st["plan"]
        if "day" in plan and fit_date(date.fromisoformat(plan["day"]), plan["slot"], self.now())[1]:
            return self._next_step(chat)                 # the slot ended while the customer was thinking
        chat.st["decision"] += 1
        self.store.add_event(chat.awb, chat.cid, "confirmed", actions=plan_actions(plan))
        return self._run_plan(chat, by="customer")

    def _run_plan(self, chat: Chat, by: str | None = None, retry: bool = False) -> list[str]:
        """`by` is who confirmed the plan. A retry leaves it out and keeps the first name."""
        st, lang = chat.st, chat.st["lang"]
        by = st["by"] = by or st.get("by", "customer")
        st.pop("kept", None)
        silent, returning = st["status"] == "opted_out", "rto" in st["plan"]
        st["awaiting"] = "writing"
        try:
            result, texts = self.writer.run(chat.tms, chat.cid, chat.awb, st, by)
        except PlanFailed as failure:
            return self._failed(chat, failure, by, silent)
        if result == WAITING:
            if silent:
                return []
            return [" ".join(texts + ([] if retry else [say("saving", lang)]))]
        st.update(awaiting=None, plan={}, returned=returning)
        if silent:
            return []
        if st["status"] == "ops" and by == "customer" and not returning:
            return [" ".join(texts)]                    # the desk took over while we were saving: the chat stays theirs
        st.update(status="returned" if returning else "resolved", desk=None)
        if not returning and not st["booked"]:          # a new address or payment does not book a delivery
            st["awaiting"] = "when"
            texts.append(say("ask_when", lang))
        return [" ".join(texts)]

    def _failed(self, chat: Chat, failure: PlanFailed, by: str, silent: bool) -> list[str]:
        st, plan, lang = chat.st, chat.st["plan"], chat.st["lang"]
        if silent:
            for key in ("address", "prepaid", "day", "slot", "rto") if failure.action != "opt_out" else plan.copy():
                plan.pop(key, None)
            if plan:
                return self._run_plan(chat)
            st["awaiting"] = None
            return []
        if failure.code == "OPTED_OUT":
            st.update(status="opted_out", awaiting=None, plan={})
            return []
        if by == "customer" and failure.action == "address" and failure.code == "NOT_SERVICEABLE":
            pin = plan["address"].pop("pincode")
            st.update(awaiting="pincode", pin_ok=None)
            return [say("unserved_pincode", lang, pin=pin)]
        if by == "customer" and failure.code in ("BAD_DATE", "SUNDAY", "SLOT_OVER"):
            return self._next_step(chat)
        return self._to_desk(chat, f"Could not save to the TMS ({failure.code})")

    def _opt_out(self, chat: Chat) -> list[str]:
        st, lang = chat.st, chat.st["lang"]
        unfinished = st["plan"] if st["awaiting"] == "writing" else {}
        if not unfinished:
            st["decision"] += 1
        st.update(status="opted_out", awaiting="writing", plan={**unfinished, "opt_out": True}, note="Said STOP")
        phone = (self.store.shipment(chat.awb) or {}).get("phone")
        self.store.add_opt_out(self._scope(chat.awb, self.store.conversation(chat.cid)["tms_key"], phone))
        self.store.save_state(chat.cid, st)             # we are silent from here, even if the TMS is down
        self._run_plan(chat, by=None if unfinished else "customer")
        return [say("opted_out", lang)]

    def _to_desk(self, chat: Chat, why: str) -> list[str]:
        chat.st.update(status="ops", awaiting=None, note=why)
        self.store.add_event(chat.awb, chat.cid, "handed_to_desk", why=why)
        return [say("handoff", chat.st["lang"])]

    def _urgent(self, chat: Chat, s: Signals) -> list[str]:
        """Danger to the customer or to our staff: no delivery questions, a person takes over."""
        st, held, saving = chat.st, chat.st["desk"], chat.st["awaiting"] == "writing"
        handoff = self._to_desk(chat, "URGENT: customer may be in danger" if s.distress else "URGENT: threat to our staff")
        if saving:
            st["awaiting"] = "writing"                      # a booking that was already confirmed is still saved
        care = [say("care", st["lang"])] if s.distress else []
        if s.opt_out:
            return care + self._opt_out(chat)
        return [] if held else care or handoff

    def _unclear(self, chat: Chat, s: Signals) -> list[str]:
        st = chat.st
        answer = "stop_hint" if s.maybe_stop else "info" if s.info else "redirect"
        return self._count(chat, say(answer, st["lang"], **st["facts"]) + " " + question(st, st["lang"]))

    # ---- helpers

    def _brand(self, name: str, source: str) -> dict:
        return DEFAULT_BRAND if source == "eval" else self.store.brand(name)

    def _scope(self, awb: str, tms_key: str, phone: str | None) -> str:
        if self.opt_out_scope == "phone" and phone:
            return "phone:" + hashlib.sha256(f"{tms_key}:{phone}".encode()).hexdigest()
        return "awb:" + awb

    @staticmethod
    def _greeting_languages(st: dict, brand: dict) -> list[str]:
        if st["lang_known"]:
            return [st["lang"]]
        return [x for x in ("en", "hinglish") if x in brand["languages"]] or [st["lang"]]

    def _send(self, chat: Chat, texts: list[str]) -> list[str]:
        texts = [t for t in texts if t]
        for t in texts:
            self.store.add_message(chat.cid, "agent", t)
        if texts:
            self.store.stamp(chat.cid, "last_out_at")
            self.store.stamp(chat.cid, "first_message_at", first_only=True)
        self._save(chat)
        return texts

    def _save(self, chat: Chat) -> None:
        st = chat.st
        self.store.save_state(chat.cid, st)
        if st["status"] == "ops":
            status = "with_desk" if st["desk"] else "needs_person"
        elif st["status"] == "resolved":
            status = "booked" if st["booked"] else "updated"
        else:
            status = SHIPMENT_STATUS[st["status"]]
        note = st["note"] if st["status"] in ("ops", "closed", "opted_out") else ""
        if st["booked"] and status == "booked":
            note = f"{date.fromisoformat(st['booked']['day']):%a %d %b}, {st['booked']['slot']}"
        elif status == "talking":
            note = {"confirm": "Waiting for a yes", "writing": "Saving to the TMS"}.get(
                st["awaiting"], f"Asked about {'the ' + st['awaiting'] if st['awaiting'] in ('address', 'pincode', 'city') else 'delivery'}")
        self.store.set_shipment_status(chat.awb, chat.cid, status, note)
