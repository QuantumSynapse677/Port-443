"""LeakLens: trace leaked text or a photo to a paper and centre, a mix of papers, a setter's memory, or nothing.
Every result is evidence with a stated uncertainty, never an automatic verdict of guilt."""

from collections import Counter

from app.core import audit
from app.core.schemas import TraceResult
from app.modules.trace import attribute, index, match, numbers, ocr, seat, settings
from app.modules.trace.parse import parse

NOTE = "This is evidence, not proof."


def _verdict(n: int, matched: int, hyps: list[dict]) -> tuple[str, float]:
    if n == 0:
        return "INCONCLUSIVE", 0.0
    frac, fab = matched / n, settings.get("FABRICATED_MATCH_FRACTION")
    if frac < fab or not hyps:
        return "FABRICATED", round(1 - 0.5 * (frac / fab), 3) if frac < fab else 0.0
    best = hyps[0]
    verdict = "SETTER_MEMORY" if best["setter"] else ("SINGLE_SOURCE" if len(best["papers"]) == 1 else "MIXED_SOURCE")
    if best["confidence"] < settings.get("MIN_CONFIDENCE"):
        return "INCONCLUSIVE", round(best["confidence"], 3)
    return verdict, round(best["confidence"], 3)


def _describe(h: dict) -> str:
    if h["setter"]:
        return f"setter {h['setter']}'s memory"
    return " + ".join(f"paper {p} (centre {c})" for p, c in zip(h["papers"], [index.forensic()["paper_centre"][p] for p in h["papers"]]))


def _evidence(n, matched, hyps, ev, verdict) -> tuple[list[str], int]:
    lines = [f"{len(matched)} of {n} items match bank questions."]
    unexplained = 0
    if hyps and verdict != "FABRICATED":
        best = hyps[0]
        f = index.forensic()
        if best["setter"]:
            mine = sum(index.bank_data()["by_id"][m.qid]["setter_id"] == best["setter"] for m in matched)
            lines.append(f"{mine} of the matched items were written by setter {best['setter']}.")
            explained = {m.item_index for m in matched if index.bank_data()["by_id"][m.qid]["setter_id"] == best["setter"]}
        else:
            explained = {m.item_index for m in matched if any(m.qid in f["paper_sets"][p] for p in best["papers"])}
            for p in best["papers"]:
                k = sum(m.qid in f["paper_sets"][p] for m in matched)
                lines.append(f"{k} of them are in paper {p} (centre {f['paper_centre'][p]}).")
            for c in best["centres"]:
                only = sum(ev[m.item_index]["numeric_centres"] == [c] for m in matched)
                if only:
                    lines.append(f"{only} template questions carry numbers given only to centre {c}.")
        unexplained = len(matched) - len(explained)
        if unexplained:
            lines.append(f"{unexplained} matched items belong to no paper in the best hypothesis - likely decoys.")
    defaults = sum(ev[m.item_index]["default_match"] for m in matched)
    if defaults:
        lines.append(f"{defaults} template questions use the setter's original numbers.")
    return lines, unexplained


def _note(verdict: str, hyps: list[dict], matched, unexplained: int) -> str:
    parts = [NOTE]
    if len(hyps) > 1:
        conf = hyps[1]["confidence"]
        parts.append(f"The strongest alternative is {_describe(hyps[1])} at {'below 1%' if conf < 0.01 else f'{conf:.0%}'} confidence.")
    if verdict == "FABRICATED":
        parts.append("Few items match the bank, so the leak looks invented; a heavily reworded real leak would look similar.")
    elif verdict == "SETTER_MEMORY":
        parts.append("The setter's original numbers point to someone with access to the bank, not to a printed paper.")
    elif unexplained:
        f = index.forensic()
        best = set(hyps[0]["papers"]) if hyps else set()
        stray = [m for m in matched if not (f["q_papers"].get(m.qid, set()) & best)]  # items the best hypothesis leaves unexplained
        others = Counter(p for m in stray for p in f["q_papers"].get(m.qid, ()))
        if others:
            p = others.most_common(1)[0][0]
            parts.append(f"Decoys from paper {p} could be an attempt to frame centre {f['paper_centre'][p]}.")
    else:
        parts.append("A leak can be retyped by someone other than the person who took it, so it identifies a paper, not a person.")
    return " ".join(parts)


def _seat(verdict: str, hyps: list[dict], items, matched) -> tuple[dict | None, str | None]:
    if verdict != "SINGLE_SOURCE":
        return None, None
    pid = hyps[0]["papers"][0]
    in_paper = [m for m in matched if m.qid in index.forensic()["paper_sets"][pid]]
    ordered = sorted(in_paper, key=lambda m: (items[m.item_index].printed_no or 10**6 + m.item_index))
    return seat.seat_hint(index.forensic()["paper_centre"][pid], [m.qid for m in ordered])


def trace_items(items, embeddings=None) -> dict:
    n = len(items)
    matched = [m for m in match.match_items(items, embeddings) if m]
    ev = {m.item_index: numbers.evidence(items[m.item_index].stem, m.qid) for m in matched}
    hyps = attribute.attribute(matched, ev)
    verdict, confidence = _verdict(n, len(matched), hyps)
    if verdict == "FABRICATED":  # P(source) = P(leak is real) x P(source | real)
        for h in hyps:
            h["confidence"] *= 1 - confidence
    lines, unexplained = _evidence(n, matched, hyps, ev, verdict)
    hint, seat_line = _seat(verdict, hyps, items, matched)
    if seat_line:
        lines.append(seat_line)
    setters = Counter(index.bank_data()["by_id"][m.qid]["setter_id"] for m in matched)
    explained_hyp = hyps[0]["explained"] if hyps and verdict != "FABRICATED" else 0
    result = TraceResult(
        verdict=verdict, confidence=confidence, n_items=n, n_matched=len(matched), n_unmatched=n - len(matched),
        decoy_estimate=round((n - explained_hyp) / n, 3) if n else 0.0,
        matches=[{"leak_index": m.item_index, "question_id": m.qid, "score": round(m.score, 3), "method": m.method,
                  "numbers": ev[m.item_index]["numbers"], "numeric_centres": ev[m.item_index]["numeric_centres"]} for m in matched],
        hypotheses=[{"papers": h["papers"], "centres": h["centres"], "log_score": round(h["log_score"], 3),
                     "confidence": round(h["confidence"], 4), "explained": h["explained"]} for h in hyps[:5]],
        setter_suspects=[{"setter_id": s, "share": round(k / len(matched), 3)} for s, k in setters.most_common(5)],
        seat_hint=hint, evidence=lines, uncertainty_note=_note(verdict, hyps, matched, unexplained)).model_dump()
    top = sorted({c for h in hyps[:1] for c in h["centres"]})
    audit.log("leak-tracer", "trace", "ok", {"verdict": verdict, "confidence": confidence, "top_centres": top, "items": n})
    return result


def trace_text(text: str) -> dict:
    return trace_items(parse(text))


def trace_image(image: bytes) -> dict:
    text = ocr.read_text(image)  # ValueError for a bad file
    return {"ocr_text": text, "result": trace_text(text)}
