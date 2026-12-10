"""Split leaked text into question items (stem plus options), keeping order and printed numbers."""

import re
from dataclasses import dataclass, field

QUESTION = re.compile(r"^\s*(?:q(?:uestion)?\s*)?[(\[]?(\d{1,3})[.):\]]\s+(.*)$", re.IGNORECASE)
OPTION = re.compile(r"^\s*[(\[]?([a-dA-D])[.)\]]\s+(.*)$")
MAX_ITEMS = 200


@dataclass
class Item:
    index: int
    printed_no: int | None
    stem: str
    options: list[str] = field(default_factory=list)
    raw: str = ""


def _numbered(lines: list[str]) -> list[dict]:
    items, current = [], None
    for line in lines:
        q, o = QUESTION.match(line), OPTION.match(line)
        if q:
            current = {"no": int(q.group(1)), "stem": [q.group(2)], "options": [], "raw": [line]}
            items.append(current)
        elif current is not None and o:
            current["options"].append(o.group(2).strip())
            current["raw"].append(line)
        elif current is not None and line.strip():
            current["stem"].append(line.strip())
            current["raw"].append(line)
    return items


def _blocks(text: str) -> list[dict]:
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) <= 1:
        blocks = [p for p in re.split(r"(?<=\?)\s+", text) if p.strip()]
    return [{"no": None, "stem": [b.strip()], "options": [], "raw": [b]} for b in blocks]


def parse(text: str) -> list[Item]:
    lines = text.replace("\r\n", "\n").split("\n")
    found = _numbered(lines) or _blocks(text)
    items = []
    for f in found:
        stem = " ".join(" ".join(f["stem"]).split())
        if len(stem.split()) < 4:
            continue
        items.append(Item(index=len(items), printed_no=f["no"], stem=stem, options=f["options"], raw="\n".join(f["raw"])))
        if len(items) == MAX_ITEMS:
            break
    return items
