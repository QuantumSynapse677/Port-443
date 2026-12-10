"""Text normalisation shared by the index and the leaks: numbers become <num>, so every centre's variant
of a template question maps to the same text."""

import re
import unicodedata

NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def normalise(text: str) -> str:
    t = NUMBER.sub("\0", unicodedata.normalize("NFKC", text).lower())
    t = re.sub(r"[^\w\s\0]", " ", t).replace("\0", " <num> ")
    return " ".join(t.split())


def extract_numbers(text: str) -> list[tuple[float, str]]:
    return [(float(m.group().replace(",", "")), m.group()) for m in NUMBER.finditer(unicodedata.normalize("NFKC", text))]
