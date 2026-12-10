"""M6 LeakLens: parsing, matching, attribution of single, mixed, setter and fabricated leaks, numeric fingerprints,
framing resistance, OCR, API and speed."""

import io
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.schemas import TraceResult
from app.main import app
from app.modules.bank import service as bank
from app.modules.papers import service as papers
from app.modules.trace import index, match, service, synth
from app.modules.trace.normalise import extract_numbers, normalise
from app.modules.trace.parse import Item, parse

client = TestClient(app)
TOKEN = {"X-Investigator-Token": "demo-investigator"}


@pytest.fixture(scope="module", autouse=True)
def world():
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))
    index.reload()


@pytest.fixture(autouse=True)
def embeddings_off(monkeypatch, request):
    if "slow" not in request.keywords:
        monkeypatch.setenv("GHOST_TRACE_EMBEDDINGS", "off")


def paper_items(centre: int, k: int, rng, exclude=()) -> list[tuple[str, list[str]]]:
    f = index.forensic()
    pool = [q for q in f["papers"][f["assignment"][centre]] if q not in exclude]
    return [synth.render_question(pool[i], centre) for i in sorted(rng.choice(len(pool), k, replace=False))]


def top(result: dict) -> dict:
    return result["hypotheses"][0]


def test_parse():
    numbered = "Q1. What is a stack data structure used for?\n(a) LIFO\n(b) FIFO\nc) Both\nD. None\n2) Which protocol uses a three-way handshake?\ncontinued line here"
    items = parse(numbered)
    assert [i.printed_no for i in items] == [1, 2] and len(items[0].options) == 4
    assert items[1].stem.endswith("continued line here")
    plain = "What is the purpose of a page table?\n\nWhy does thrashing reduce CPU utilisation?"
    assert len(parse(plain)) == 2
    merged = "What is a deadlock in operating systems? Why is round robin fair to all processes? Ok."
    assert len(parse(merged)) == 2  # the short third part is dropped
    noisy = "1. Whlch protocoI resolves an IP address to a MAC address?\n2. What does a TLB cache in the memory unit?"
    assert len(parse(noisy)) == 2


def test_normalise_and_numbers():
    assert normalise("A cache of 1,024 lines, 2.5 ns!") == "a cache of <num> lines <num> ns"
    assert extract_numbers("hit time 2.5 ns, 1,024 lines, 7 ways") == [(2.5, "2.5"), (1024.0, "1,024"), (7.0, "7")]


def test_match_accuracy():
    rng = np.random.default_rng(5)
    qs = index.bank_data()["questions"]
    picks = rng.choice(len(qs), 200, replace=False)
    items = [Item(i, None, synth.edit_words(qs[p]["text"], 0.10, rng)) for i, p in enumerate(picks)]
    found = match.match_items(items)
    right = sum(m is not None and m.qid == qs[p]["id"] for m, p in zip(found, picks))
    invented = [Item(i, None, synth.invented(rng)[0]) for i in range(100)]
    accepted = sum(m is not None for m in match.match_items(invented))
    print(f"edited bank questions matched correctly: {right}/200; invented accepted: {accepted}/100")
    assert right >= 190 and accepted <= 5


def test_clean_single_leak():
    text, truth = synth.make_leak("single", np.random.default_rng(11), n=60)
    r = service.trace_text(text)
    assert r["verdict"] == "SINGLE_SOURCE" and top(r)["papers"] == truth["papers"] and r["confidence"] >= 0.9


def test_single_with_edits_and_decoys():
    text, truth = synth.make_leak("single", np.random.default_rng(12), n=60, edit=0.10, decoy=0.20)
    assert top(service.trace_text(text))["papers"] == truth["papers"]


def test_mixed_sources():
    rng = np.random.default_rng(13)
    a, b, c = 21, 222, 432
    pa = paper_items(a, 30, rng)
    pb = paper_items(b, 30, rng)
    r2 = service.trace_text(synth.render_text(pa + pb))
    f = index.forensic()
    assert r2["verdict"] == "MIXED_SOURCE" and set(top(r2)["papers"]) == {f["assignment"][a], f["assignment"][b]}
    r3 = service.trace_text(synth.render_text(pa + pb + paper_items(c, 30, rng)))
    assert set(top(r3)["papers"]) == {f["assignment"][x] for x in (a, b, c)}


def test_setter_memory():
    text, truth = synth.make_leak("setter", np.random.default_rng(14), n=40)
    r = service.trace_text(text)
    assert r["verdict"] == "SETTER_MEMORY" and r["setter_suspects"][0]["setter_id"] == truth["setter"]


def test_fabricated():
    rng = np.random.default_rng(15)
    items = [synth.invented(rng) for _ in range(40)] + paper_items(77, 8, rng)
    assert service.trace_text(synth.render_text(items))["verdict"] == "FABRICATED"


def _shared_pair():
    f, b = index.forensic(), index.bank_data()["by_id"]
    for q in sorted(f["variants"]):
        ps = sorted(f["q_papers"][q])
        for i, pa in enumerate(ps):
            for pb in ps[i + 1:]:
                shared = sorted(f["paper_sets"][pa] & f["paper_sets"][pb])
                if len(shared) >= 4 and any(b[s]["template"] for s in shared):
                    return pa, pb, shared
    raise AssertionError("no pair of papers shares 4 questions including a template")


def test_numeric_fingerprint():
    pa, pb, shared = _shared_pair()
    f = index.forensic()
    for pid in (pa, pb):
        centre = f["paper_centre"][pid]
        r = service.trace_text(synth.render_text([synth.render_question(q, centre) for q in shared]))
        assert top(r)["centres"] == [centre], (pid, r["hypotheses"][:2])


def test_framing_attempt():
    rng = np.random.default_rng(16)
    f = index.forensic()
    true_items = paper_items(301, 48, rng)
    framing = paper_items(302, 12, rng, exclude=f["paper_sets"][f["assignment"][301]])
    r = service.trace_text(synth.render_text(true_items + framing))
    assert top(r)["papers"] == [f["assignment"][301]] and r["verdict"] == "SINGLE_SOURCE"


@pytest.mark.slow
def test_image_leak(monkeypatch):
    from PIL import Image, ImageDraw, ImageFont

    monkeypatch.setenv("GHOST_TRACE_EMBEDDINGS", "off")
    rng = np.random.default_rng(17)
    items = paper_items(150, 25, rng)
    font = ImageFont.load_default(size=26)
    lines = []
    for n, (stem, _) in enumerate(items, start=1):
        words, line = f"{n}. {stem}".split(), ""
        for w in words:
            if len(line) + len(w) > 95:
                lines.append(line)
                line = ""
            line += w + " "
        lines += [line, ""]
    img = Image.new("RGB", (1600, 40 + 34 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    for k, line in enumerate(lines):
        draw.text((30, 20 + 34 * k), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    started = time.perf_counter()
    out = service.trace_image(buf.getvalue())
    print(f"OCR trace of a {img.size} image: {time.perf_counter() - started:.1f} s, verdict {out['result']['verdict']}")
    assert top(out["result"])["papers"] == [index.forensic()["assignment"][150]]


def test_api():
    no_token = client.post("/api/trace/text", json={"text": "1. What is a stack?"})
    assert no_token.status_code == 403 and no_token.json()["code"] == "BAD_CREDENTIAL"
    sample = client.post("/api/trace/sample", json={"kind": "single", "seed": 3}, headers=TOKEN).json()
    res = client.post("/api/trace/text", json={"text": sample["text"]}, headers=TOKEN)
    assert res.status_code == 200
    result = TraceResult.model_validate(res.json())
    assert result.uncertainty_note.startswith("This is evidence, not proof.")
    assert result.hypotheses[0].papers == sample["truth"]["papers"]
    bad = client.post("/api/trace/image", files={"file": ("x.gif", b"GIF89a....", "image/gif")}, headers=TOKEN)
    assert bad.status_code == 400


def test_speed():
    text, _ = synth.make_leak("single", np.random.default_rng(18), n=90)
    service.trace_text(text)  # warm the caches
    started = time.perf_counter()
    service.trace_text(text)
    seconds = time.perf_counter() - started
    print(f"90-item trace, embeddings off: {seconds:.2f} s")
    assert seconds < 1.0


@pytest.mark.slow
def test_speed_with_embeddings(monkeypatch):
    monkeypatch.setenv("GHOST_TRACE_EMBEDDINGS", "on")
    text, truth = synth.make_leak("single", np.random.default_rng(19), n=90, edit=0.05)
    service.trace_text(text)  # loads the model and the cached bank embeddings
    started = time.perf_counter()
    r = service.trace_text(text)
    seconds = time.perf_counter() - started
    print(f"90-item trace, embeddings on: {seconds:.2f} s")
    assert seconds < 3.0 and top(r)["papers"] == truth["papers"]


def test_seat_hint():
    pytest.importorskip("app.modules.printing.service")
