"""Numeric fingerprints: which centres' variant numbers (or the setter's defaults) appear in a leaked template question."""

from app.modules.trace import index
from app.modules.trace.normalise import extract_numbers


def _one_digit_apart(a: str, b: str) -> bool:
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1


def _present(value, numbers: list[tuple[float, str]]) -> float:
    """1 if the value appears, 0.5 if a number differs from it in exactly one digit (OCR), else 0."""
    if any(abs(v - float(value)) < 1e-9 for v, _ in numbers):
        return 1.0
    return 0.5 if any(_one_digit_apart(s, str(value)) for _, s in numbers) else 0.0


def evidence(text: str, qid: str) -> dict:
    """{numbers, numeric_centres, default_match} for a matched item; empty for non-template questions."""
    q = index.bank_data()["by_id"][qid]
    nums = extract_numbers(text)
    out = {"numbers": [v for v, _ in nums], "numeric_centres": [], "default_match": False}
    if not q["template"]:
        return out
    full, half = [], []
    for centre, values in index.forensic()["variants"].get(qid, {}).items():
        marks = [_present(v, nums) for v in values.values()]
        if all(m == 1.0 for m in marks):
            full.append(centre)
        elif min(marks) > 0 and sum(m < 1 for m in marks) == 1:
            half.append(centre)
    out["numeric_centres"] = sorted(full or half)
    out["default_match"] = all(_present(v, nums) == 1.0 for v in q["template"]["defaults"].values())
    return out
