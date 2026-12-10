"""M5 endpoints: verify before print, per-seat copies, PDFs, page QR codes, receipts and the scanner."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.modules.printing import schemas, service
from app.modules.vault.timeclient import TimeServerUnavailable

router = APIRouter(prefix="/api", tags=["printing"])


def _guard(fn, *args):
    try:
        return fn(*args)
    except TimeServerUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (KeyError, ValueError, IndexError) as exc:
        raise HTTPException(status_code=404, detail=f"Not found: {exc}") from exc


@router.get("/print/{c}/verify", response_model=schemas.VerifyResponse)
def verify(c: int) -> dict:
    return _guard(service.verify_before_print, c)


@router.post("/print/{c}/copies", response_model=schemas.CopiesResponse)
def copies(c: int, req: schemas.CopiesRequest) -> dict:
    return {"copy_ids": _guard(service.make_copies, c, req.seats)}


@router.get("/print/{c}/copies", response_model=list[schemas.CopyOut])
def list_copies(c: int) -> list[dict]:
    return service.list_copies(c)


@router.get("/print/copy/{copy_id}.pdf")
def pdf(copy_id: str) -> Response:
    data = _guard(service.render_pdf, copy_id)
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{copy_id}.pdf"'})


@router.get("/print/copy/{copy_id}/qr/{page}.png")
def qr_png(copy_id: str, page: int) -> Response:
    return Response(content=_guard(service.qr_png, copy_id, page), media_type="image/png")


@router.post("/print/receipt", response_model=schemas.ReceiptResponse)
def receipt(req: schemas.ReceiptRequest) -> dict:
    try:
        return service.sign_receipt(req.printer_id, req.copy_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/print/receipt/{receipt_id}/verify")
def verify_receipt(receipt_id: int) -> dict:
    return {"valid": service.verify_receipt(receipt_id)}


@router.post("/scan/verify", response_model=schemas.ScanResponse)
def scan(req: schemas.ScanRequest) -> dict:
    return service.verify_qr(req.qr, req.scanned_at_seat)
