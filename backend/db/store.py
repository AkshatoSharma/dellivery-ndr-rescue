"""The only file that talks to SQLite."""
import json
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql").read_text()
DEFAULT_BRAND = {"tone": "friendly", "actions": ["reattempt", "address", "prepaid", "rto"],
                 "languages": ["en", "hinglish", "hi", "ta"]}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def query(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def one(self, sql: str, *args) -> dict | None:
        rows = self.query(sql, *args)
        return rows[0] if rows else None

    # shipments
    def add_shipment(self, ndr: dict, source: str) -> bool:
        """True if this NDR is new to us."""
        customer, items = ndr["customer"], ndr.get("items") or [{"name": "parcel"}]
        return bool(self.query(
            "INSERT INTO shipments (awb, ndr_id, brand, reason, attempt_no, attempted_at, cod, item, name, phone, "
            "language, address, source, status_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(awb) DO NOTHING RETURNING awb",
            ndr["awb"], ndr["ndr_id"], ndr["brand"], ndr["reason_code"], ndr["attempt_no"], ndr["attempted_at"],
            ndr["cod_amount"], items[0]["name"], customer.get("name") or "", customer.get("phone") or "",
            customer.get("preferred_language"), json.dumps(ndr["address"], ensure_ascii=False), source, now_iso()))

    def shipment(self, awb: str) -> dict | None:
        return self.one("SELECT * FROM shipments WHERE awb=?", awb)

    def set_shipment_status(self, awb: str, cid: str, status: str, note: str) -> None:
        """Only the shipment's current chat may change what the desk sees."""
        self.query("UPDATE shipments SET note=?, status_at=CASE WHEN status=? THEN status_at ELSE ? END, status=? "
                   "WHERE awb=? AND conversation_id=?", note, status, now_iso(), status, awb, cid)

    # conversations
    def create_conversation(self, awb: str, tms_key: str, source: str, state: dict) -> str:
        cid = uuid.uuid4().hex
        self.query("INSERT INTO conversations (id, awb, tms_key, source, status, state, token, created_at) "
                   "VALUES (?,?,?,?,?,?,?,?)", cid, awb, tms_key, source, state["status"], json.dumps(state),
                   secrets.token_urlsafe(32), now_iso())
        # A test-hook chat never takes the place of a real customer's chat.
        self.query("UPDATE shipments SET conversation_id=? WHERE awb=? AND NOT (?='eval' AND EXISTS "
                   "(SELECT 1 FROM conversations c WHERE c.id=shipments.conversation_id AND c.source!='eval'))", cid, awb, source)
        return cid

    def conversation(self, cid: str) -> dict | None:
        row = self.one("SELECT * FROM conversations WHERE id=?", cid)
        if row:
            row["state"] = json.loads(row["state"])
        return row

    def conversation_by_token(self, token: str) -> dict | None:
        row = self.one("SELECT id FROM conversations WHERE token=?", token)
        return self.conversation(row["id"]) if row else None

    def save_state(self, cid: str, state: dict) -> None:
        self.query("UPDATE conversations SET status=?, state=? WHERE id=?",
                   state["status"], json.dumps(state, ensure_ascii=False), cid)

    def stamp(self, cid: str, column: str, first_only: bool = False) -> None:
        assert column in ("first_message_at", "last_out_at", "last_in_at", "resolved_at", "booked_at")
        value = f"COALESCE({column}, ?)" if first_only else "?"
        self.query(f"UPDATE conversations SET {column}={value} WHERE id=?", now_iso(), cid)

    def clear_booking(self, cid: str) -> None:
        self.query("UPDATE conversations SET booked_at=NULL WHERE id=?", cid)

    # messages and timeline
    def add_message(self, cid: str, sender: str, text: str) -> None:
        self.query("INSERT INTO messages (conversation_id, sender, text, at) VALUES (?,?,?,?)",
                   cid, sender, text, now_iso())

    def messages(self, cid: str, after: int = 0) -> list[dict]:
        return self.query("SELECT id, sender, text, at FROM messages WHERE conversation_id=? AND id>? ORDER BY id",
                          cid, after)

    def add_event(self, awb: str, cid: str | None, kind: str, **detail) -> None:
        self.query("INSERT INTO events (awb, conversation_id, kind, detail, at) VALUES (?,?,?,?,?)",
                   awb, cid, kind, json.dumps(detail, ensure_ascii=False), now_iso())

    def events(self, awb: str) -> list[dict]:
        rows = self.query("SELECT kind, detail, at FROM events WHERE awb=? ORDER BY id", awb)
        return [{**r, "detail": json.loads(r["detail"])} for r in rows]

    # TMS writes
    def begin_write(self, cid: str, awb: str, action: str, decision: str) -> int:
        """Record the write before sending it. Returns how many rounds it has had."""
        return self.one(
            "INSERT INTO tms_writes (conversation_id, awb, action, decision, status, rounds, at) "
            "VALUES (?,?,?,?,'pending',1,?) "
            "ON CONFLICT(decision, action) DO UPDATE SET rounds=rounds+1, status='pending' RETURNING rounds",
            cid, awb, action, decision, now_iso())["rounds"]

    def end_write(self, action: str, decision: str, status: str) -> None:
        self.query("UPDATE tms_writes SET status=? WHERE decision=? AND action=?", status, decision, action)

    def pending_writes(self) -> list[str]:
        """Conversations with a write that is confirmed but not settled."""
        return [r["conversation_id"] for r in self.query(
            "SELECT DISTINCT conversation_id FROM tms_writes WHERE status='pending'")]

    # opt-outs and brands
    def add_opt_out(self, scope: str) -> None:
        self.query("INSERT OR IGNORE INTO opt_outs VALUES (?,?)", scope, now_iso())

    def is_opted_out(self, scope: str) -> bool:
        return self.one("SELECT 1 AS x FROM opt_outs WHERE scope=?", scope) is not None

    def brand(self, name: str) -> dict:
        row = self.one("SELECT config FROM brands WHERE name=?", name)
        return {**DEFAULT_BRAND, **(json.loads(row["config"]) if row else {})}

    def save_brand(self, name: str, config: dict) -> None:
        self.query("INSERT OR REPLACE INTO brands VALUES (?,?)", name, json.dumps(config))

    # LLM usage
    def add_llm_usage(self, cid: str, input_tokens: int, output_tokens: int, ok: bool, ms: int) -> None:
        self.query("INSERT INTO llm_usage (conversation_id, input_tokens, output_tokens, ok, ms, at) "
                   "VALUES (?,?,?,?,?,?)", cid, input_tokens, output_tokens, int(ok), ms, now_iso())

    def llm_calls_today(self) -> int:
        return self.one("SELECT COUNT(*) AS n FROM llm_usage WHERE at >= ?", now_iso()[:10])["n"]
