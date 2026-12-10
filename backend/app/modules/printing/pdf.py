"""Per-seat PDF copies (ReportLab, A4). Rendered on request and never stored."""

import io
import textwrap

from app.core import config
from app.modules.printing import qr, shuffle
from app.modules.vault.centre_device import CentreDevice

PER_PAGE = 11
WRAP = 100


def _questions(cid: str) -> list[list[str]]:
    """Lines per question in the seat's order, options in the seat's option order."""
    centre, seat = shuffle.parse_copy_id(cid)
    paper = {q["qid"]: q for q in CentreDevice(centre).read_paper()["questions"]}
    blocks = []
    for n, item in enumerate(shuffle.seat_layout(centre, seat), start=1):
        q = paper[item["qid"]]
        lines = textwrap.wrap(f"{n}. {q['text']}", WRAP)
        lines += [f"    ({'abcd'[k]}) {q['options'][o]}" for k, o in enumerate(item["option_order"])]
        blocks.append(lines)
    return blocks


def pages(cid: str) -> list[dict]:
    """Each page: the exact strings drawn on it and its canonical text (what the QR signs)."""
    centre, seat = shuffle.parse_copy_id(cid)
    blocks = _questions(cid)
    chunks = [blocks[i:i + PER_PAGE] for i in range(0, len(blocks), PER_PAGE)]
    out = []
    for p, chunk in enumerate(chunks, start=1):
        header = f"VertechX 14.0 · Ghost Paper · Exam {config.EXAM_ID} · Centre {centre:03d} · Seat {seat:03d} · Copy {cid}"
        footer = f"Page {p} of {len(chunks)} · Verify with the Ghost Paper invigilator scanner"
        lines = [header] + [line for block in chunk for line in block] + [footer]
        out.append({"page": p, "lines": lines, "text": "\n".join(lines)})
    return out


def qr_png(cid: str, page: int) -> bytes:
    centre, seat = shuffle.parse_copy_id(cid)
    p = pages(cid)[page - 1]
    return qr.qr_png_bytes(qr.make_qr_payload(centre, seat, page, p["text"]))


def render_pdf(cid: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    centre, seat = shuffle.parse_copy_id(cid)
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    for p in pages(cid):
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(15 * mm, height - 15 * mm, p["lines"][0])
        pdf.setFont("Helvetica", 9)
        y = height - 25 * mm
        for line in p["lines"][1:-1]:
            pdf.drawString(15 * mm, y, line)
            y -= 4.6 * mm
        pdf.setFont("Helvetica-Oblique", 8)
        pdf.drawString(15 * mm, 12 * mm, p["lines"][-1])
        payload = qr.make_qr_payload(centre, seat, p["page"], p["text"])
        pdf.drawImage(ImageReader(io.BytesIO(qr.qr_png_bytes(payload))), width - 43 * mm, 8 * mm, 28 * mm, 28 * mm)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()
