"""In-memory TMS that copies what the real sandbox did on 24 Dec 2026.

faults: a list consumed one per request.
  "500"     fails before doing anything
  "lost"    does the work, then the connection drops
  "lost500" does the work, then answers 500
  "429"     refuses with Retry-After: 7
"""
import json
from datetime import date, timedelta

import httpx

TODAY = date(2026, 12, 24)   # a Thursday, so 27 Dec is the Sunday


class Clock:
    """Fake time: sleeping just moves the clock, so tests finish instantly."""
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeTMS:
    def __init__(self, clock, ndrs=1):
        self.clock, self.faults, self.requests = clock, [], []
        self.replays, self.ships, self.ndrs = {}, {}, []
        self.today, self.limit, self.brand = TODAY, 30, "boAt"
        self.pick_fault = lambda: self.faults.pop(0) if self.faults else None
        for i in range(ndrs):
            awb = f"AWB{i}"
            self.ndrs.append({"ndr_id": f"NDR{i}", "awb": awb, "status": "open"})
            self.ships[awb] = {
                "awb": awb, "status": "NDR", "payment_mode": "COD", "next_attempt": None,
                "opted_out": False, "timeline": [],
                "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"}}

    def add(self, awb, reason, lang="en"):
        """A full NDR, shaped like the sandbox: the remark does not match the reason."""
        self.ndrs.append({
            "ndr_id": "N" + awb, "awb": awb, "status": "open", "brand": self.brand, "reason_code": reason,
            "courier_remark": "Phone switched off, no answer at door", "attempt_no": 1, "attempted_at": "2026-12-24T04:00:00.000Z", "cod_amount": 399,
            "customer": {"name": "Kavya Sharma", "phone": "9876504321", "preferred_language": lang},
            "items": [{"sku": "S", "name": "Kurta", "qty": 1}],
            "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"}})
        self.ships[awb] = {
            "awb": awb, "status": "NDR", "payment_mode": "COD", "next_attempt": None, "opted_out": False,
            "timeline": [], "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"}}

    def events(self, awb, name):
        return [e for e in self.ships[awb]["timeline"] if e == name]

    def handler(self, req: httpx.Request) -> httpx.Response:
        now = self.clock()
        self.requests.append((now, req))
        if sum(1 for t, _ in self.requests if now - t < 60) > self.limit:
            return httpx.Response(429, headers={"Retry-After": "7"}, json={})
        fault = self.pick_fault()
        if fault == "500":
            return httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "x"}})
        if fault == "429":
            return httpx.Response(429, headers={"Retry-After": "7"}, json={})
        status, out = self.route(req)
        if fault == "lost":
            raise httpx.ReadTimeout("lost", request=req)
        if fault == "lost500":
            return httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "x"}})
        return httpx.Response(status, json=out)

    def route(self, req):
        parts = req.url.path.strip("/").split("/")
        if parts[1] == "ndr":
            q = req.url.params
            if "awb" in q:
                rows = [n for n in self.ndrs if n["awb"] == q["awb"]]
                return 200, {"data": rows, "total": len(rows), "next_page": None}
            rows = [n for n in self.ndrs if n["status"] == q["status"]]
            page, size = int(q["page"]), int(q["per_page"])
            more = page * size < len(rows)
            return 200, {"data": rows[(page - 1) * size:page * size], "total": len(rows),
                         "next_page": page + 1 if more else None}
        if parts[1] == "pincodes":
            valid = len(parts[2]) == 6
            return 200, {"valid": valid, "serviceable": valid and parts[2] != "999999"}
        if parts[1] == "sandbox":
            body = json.loads(req.content)
            awb = f"TEST{len(self.ndrs)}"
            self.add(awb, body["reason_code"], body["language"])
            return 201, self.ndrs[-1]
        ship = self.ships.get(parts[2])
        if not ship:
            return 404, {"error": {"code": "NOT_FOUND", "message": "No such shipment"}}
        if req.method == "GET":
            return 200, json.loads(json.dumps(ship))
        key = req.headers.get("Idempotency-Key")
        if key in self.replays:              # same key: old answer, new body IGNORED
            return 200, self.replays[key]
        body = json.loads(req.content)
        action = parts[3]
        if ship["opted_out"] and action == "reattempt":
            return 409, {"error": {"code": "OPTED_OUT", "message": "Customer opted out of messages"}}
        if action == "reattempt":
            d = date.fromisoformat(body["date"])
            if d.weekday() == 6:
                return 422, {"error": {"code": "SUNDAY", "message": "No deliveries on Sunday"}}
            if not self.today <= d <= self.today + timedelta(days=3):
                return 422, {"error": {"code": "BAD_DATE", "message": "out of range"}}
            ship.update(status="REATTEMPT_SCHEDULED",
                        next_attempt={"date": body["date"], "slot": body["slot"]})
        elif action == "address":
            if body["pincode"] == "999999":
                return 422, {"error": {"code": "NOT_SERVICEABLE", "message": "We do not deliver"}}
            ship["address"] = {**body, "landmark": body.get("landmark") or None}   # "" comes back as null
        elif action == "payment-mode":
            ship.update(payment_mode="PREPAID_PENDING", payment_link="https://pay.example/x")
        elif action == "rto":
            ship["status"] = "RTO_CONFIRMED"
        elif action == "opt-out":
            ship["opted_out"] = True
        ship["timeline"].append(action)
        out = json.loads(json.dumps(ship))
        if key:
            self.replays[key] = out
        return 200, out
