"""Remove personal data before any text leaves for an LLM."""
import re

from backend.services.language.vocabulary import ADDRESS_CUE, clean

LONG_NUMBER = re.compile(r"\+?\d(?:[\s\-.()]*\d){3,}")
EMAIL = re.compile(r"\S+@\S+")


def looks_like_address(text: str) -> bool:
    return bool(ADDRESS_CUE.search(clean(text)) and re.search(r"\d", clean(text)))


def mask(text: str, first_name: str = "") -> str:
    text = EMAIL.sub("[EMAIL]", LONG_NUMBER.sub("[NUMBER]", clean(text)))
    if len(first_name) > 1:
        text = re.sub(re.escape(first_name.lower()), "[NAME]", text)
    return text
