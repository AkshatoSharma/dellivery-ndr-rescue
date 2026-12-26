"""Gemini against Claude on 60 messages that were never used to tune the rules or the prompt.

    python -m scripts.compare_llms

Gemini comes from .env. Claude joins when ANTHROPIC_API_KEY is set. Both get our real prompt and the same messages.
"""
import json
import os
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

from backend.config import Settings
from backend.db.store import Store
from backend.services.llm import LLMReader
from backend.services.masking import mask

CASES = [json.loads(line) for line in Path("tests/label_cases.jsonl").read_text("utf-8").splitlines()]
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50), "claude-haiku-5-5": (0.10, 0.50)}      # USD per million tokens, December 2026
RISKY = {"refuse", "opt_out"}


def run(name: str, settings: Settings, pause: float) -> None:
    store, right, languages, wrong, risky = Store(), 0, Counter(), [], 0
    reader = LLMReader(settings, store)
    for case in CASES:
        time.sleep(pause)
        reader.failures = 0
        meaning = reader.classify("compare", mask(case["text"]), case["asked"])
        got = meaning.intent if meaning else "no answer"
        if got in case["labels"]:
            right += 1
            languages[case["lang"]] += 1
        else:
            wrong.append(f"  {case['text']}  -> {got}, wanted {' or '.join(case['labels'])}")
            risky += got in RISKY
    use = store.one("SELECT SUM(input_tokens) AS i, SUM(output_tokens) AS o, AVG(ms) AS ms, MAX(ms) AS slowest FROM llm_usage")
    totals = Counter(case["lang"] for case in CASES)
    price = PRICES.get(settings.llm_model)
    print(f"\n{name}: {right}/{len(CASES)} right  (" + ", ".join(f"{x} {languages[x]}/{totals[x]}" for x in totals) + ")")
    print(f"  wrongly said return or stop: {risky}   average {use['ms']:.0f} ms, slowest {use['slowest']} ms")
    if price:
        rupees = (use["i"] * price[0] + use["o"] * price[1]) / 1e6 * settings.usd_to_inr
        print(f"  paid price for 1,000 messages: ₹{rupees / len(CASES) * 1000:.2f}")
    print("\n".join(wrong))


if __name__ == "__main__":
    base, tried = Settings.from_env(), 0
    if base.llm_provider == "gemini" and base.llm_api_key:
        tried += 1
        print("Gemini takes about 6 minutes, because the free plan needs a pause between messages.", flush=True)
        run(f"Gemini ({base.llm_model})", base, 6)
    if os.environ.get("ANTHROPIC_API_KEY"):
        tried += 1
        run("Claude (claude-haiku-5-5)", replace(base, llm_provider="anthropic", llm_model="claude-haiku-5-5",
                                                 llm_api_key=os.environ["ANTHROPIC_API_KEY"]), 0.5)
    else:
        print("\nClaude was not tested: ANTHROPIC_API_KEY is not set.")
    if not tried:
        raise SystemExit("No LLM key found in .env")
