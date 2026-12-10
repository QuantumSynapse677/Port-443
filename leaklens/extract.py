"""Split a leaked text into questions (owner: P3). Blueprint 4.4."""


def split_questions(text: str) -> list[dict]:
    """Return [{"n": question number or None, "stem": str, "options": [str, ...]}].
    Split on numbering (Q12. / 12) / 12.) and option markers ((a) / A) / a.).
    Text with no numbering at all: one question per paragraph."""
    raise NotImplementedError("P3")
