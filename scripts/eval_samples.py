"""Play the 300 sample conversations and compare the TMS with the gold outcome.

    python -m scripts.eval_samples

The clock is fixed to Monday 21 Dec 2026, so "day after tomorrow" is never a Sunday.
"""
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from backend.services.language.replies import LANGS, T
from backend.services.planning import IST
from tests.helpers import Chat

SAMPLES = Path("data/sample_conversations.jsonl")
MONDAY = datetime(2026, 12, 21, 9, 0, tzinfo=IST)
WRITES = {"reattempt": ["reattempt"], "address_update": ["address"], "prepaid": ["payment-mode"],
          "rto": ["rto"], "opt_out": ["opt-out"]}


def reply_language(text: str) -> str | None:
    for lang in LANGS:
        for t in T.values():
            fixed = [re.escape(p) for p in re.split(r"\{\w+\}", t[lang])]
            if len("".join(fixed)) > 12 and re.search(".*?".join(fixed), text, re.S):
                return lang
    return None


def problems(sample: dict) -> list[str]:
    gold, action, turns = sample["gold"], sample["gold"]["action"], sample["customer_turns"]
    chat = Chat(sample["reason_code"], sample["language"], now=MONDAY)
    said = [chat.agent.reply(chat.cid, t) for t in turns] or [chat.agent.remind(chat.cid) for _ in range(3)]
    ship, status, bad = chat.ship, chat.state["status"], []
    if ship["timeline"] != WRITES.get(action, []):
        bad.append(f"writes {ship['timeline']}")
    if action == "reattempt" and ship["next_attempt"] != {"date": f"2026-12-{21 + gold['day_offset']}", "slot": gold["slot"]}:
        bad.append(f"slot {ship['next_attempt']}")
    if action == "address_update" and any(ship["address"].get(k) != gold[k] for k in ("line1", "landmark", "pincode")):
        bad.append(f"address {ship['address']}")
    if action == "opt_out" and (len(said[-1]) != 1 or chat.say("hello?") or chat.agent.remind(chat.cid)):
        bad.append("messaged after STOP")
    if action == "no_reply" and ([len(r) for r in said] != [1, 0, 0] or status != "ops"):
        bad.append("reminder flow")
    if action in ("close_politely", "redirect") and status != {"close_politely": "closed", "redirect": "open"}[action]:
        bad.append(f"status {status}")
    text = " ".join(t for r in said for t in r)
    if action == "redirect" and T["redirect"][chat.state["lang"]].split("{")[0] not in text:
        bad.append("not steered back")
    if turns and action != "opt_out" and reply_language(text) != sample["language"]:
        bad.append(f"replied in {reply_language(text)}")
    return bad


if __name__ == "__main__":
    total, right = Counter(), Counter()
    for line in SAMPLES.read_text("utf-8").splitlines():
        sample = json.loads(line)
        bad = problems(sample)
        for group in (sample["gold"]["action"], "in " + sample["language"], "ALL"):
            total[group] += 1
            right[group] += not bad
        if bad:
            print(sample["conversation_id"], sample["customer_turns"], "->", "; ".join(bad))
    for group in total:
        print(f"{group:<16} {right[group]:>3}/{total[group]}")
