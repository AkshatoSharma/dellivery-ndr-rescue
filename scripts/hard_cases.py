"""Score the agent on conversations that were written before the rules were checked against them.

    python -m scripts.hard_cases            (add an LLM through .env to compare)
"""
import json
from pathlib import Path

from backend.config import Settings
from backend.db.store import Store
from backend.services.llm import LLMReader
from tests.helpers import Chat

CASES = Path("tests/hard_cases.jsonl")


def run(case: dict, reader=None) -> str | None:
    """None if the case passed, otherwise what went wrong."""
    chat, expect = Chat(case["reason"], case["language"], reader=reader), case["expect"]
    chat.say(*case["turns"])
    writes, slot = chat.ship["timeline"], chat.ship["next_attempt"]
    if "slot" in expect:
        want = {"date": f"2026-12-{expect['slot'][0]}", "slot": expect["slot"][1]}
        return None if slot == want and writes == ["reattempt"] else f"slot {slot}, writes {writes}"
    if writes != expect["writes"]:
        return f"writes {writes}, wanted {expect['writes']}"
    if expect.get("status", chat.state["status"]) != chat.state["status"]:
        return f"status {chat.state['status']}, wanted {expect['status']}"
    return None


if __name__ == "__main__":
    usage = Store()
    reader = LLMReader(Settings.from_env(), usage)
    print("LLM:", reader.settings.llm_model if reader.enabled else "off")
    cases = [json.loads(line) for line in CASES.read_text("utf-8").splitlines()]
    failed = 0
    for case in cases:
        problem = run(case, reader)
        if problem:
            failed += 1
            print(f"{case['id']:>3} {case['turns']} -> {problem}")
    print(f"{len(cases) - failed}/{len(cases)} passed")
    calls = usage.one("SELECT COUNT(*) AS n, SUM(ok) AS ok, SUM(input_tokens) AS i, SUM(output_tokens) AS o, AVG(ms) AS ms FROM llm_usage")
    if calls["n"]:
        price = reader.settings
        rupees = (calls["i"] * price.llm_input_price + calls["o"] * price.llm_output_price) / 1e6 * price.usd_to_inr
        print(f"{calls['n']} LLM calls, {calls['ok']} usable, {calls['ms']:.0f} ms average, ₹{rupees:.3f} in total")
