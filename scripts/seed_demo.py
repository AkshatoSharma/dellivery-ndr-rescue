"""Fill the console with demo chats by playing sample customers against the TMS.

    python -m scripts.seed_demo 15

The chats are saved as "demo", so they are never mixed up with live customers. Uses the
settings in .env and the same database as the app. About 6 TMS requests per chat.
"""
import json
import random
import sys
import uuid
from pathlib import Path

from backend.api.auth import NAMES
from backend.config import Settings
from backend.db.store import Store
from backend.services.agent import Agent
from backend.services.llm import LLMReader
from backend.services.tms import TMSClient

if __name__ == "__main__":
    settings, count = Settings.from_env(), int(sys.argv[1]) if len(sys.argv) > 1 else 15
    if not settings.tms_api_key:
        raise SystemExit("Set TMS_API_KEY in .env first")
    store, tms = Store(settings.db_path), TMSClient(settings.tms_api_key, settings.tms_base_url)
    agent = Agent(store, lambda key: tms, LLMReader(settings, store))
    samples = [json.loads(line) for line in Path("data/sample_conversations.jsonl").read_text("utf-8").splitlines()]
    for sample in random.Random(count).sample([s for s in samples if s["customer_turns"]], count):
        ndr = tms.create_test_ndr(sample["reason_code"], sample["language"], random.choice(NAMES), str(uuid.uuid4()))
        cid, _ = agent.start(settings.tms_api_key, ndr["awb"], source="demo")
        for text in sample["customer_turns"]:
            agent.reply(cid, text)
        print(ndr["awb"], sample["language"], "->", store.shipment(ndr["awb"])["status"])
