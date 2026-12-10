"""M4 offline release: the same signed bundle over an untrusted SMS gateway, opened with the same checks."""

import io
import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core import crypto
from app.core.db import SessionLocal
from app.core.errors import SecurityViolation
from app.core.models import Centre, utcnow
from app.main import app
from app.modules.bank import service as bank
from app.modules.offline import payload, service, sms_gateway
from app.modules.papers import service as papers
from app.modules.vault import centres, lock, release_service, service as vault
from app.modules.vault.trustee_device import TrusteeDevice

client = TestClient(app)


def approve(j: int, exam_id: str) -> None:
    a = TrusteeDevice(j).approve(exam_id)
    release_service.submit_approval(a["payload"], a["signature"], a["shares"])


def make_exam(name: str, seconds: int, ids: list[int], trustees=(1, 2, 3)) -> None:
    vault.provision(lock.iso_z(utcnow() + timedelta(seconds=seconds)), exam_id=name, centre_ids=ids)
    for j in trustees:
        approve(j, name)


def code_of(fn, *args, **kwargs) -> str:
    with pytest.raises(SecurityViolation) as exc:
        fn(*args, **kwargs)
    return exc.value.code.value


@pytest.fixture(scope="module")
def offline_ids():
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))
    centres.ensure_centres()
    with SessionLocal() as db:
        ids = sorted(db.scalars(select(Centre.id).where(Centre.online.is_(False))).all())[:5]
    make_exam("OFF-TEST", -1, ids)
    return ids


def test_describe():
    d = payload.describe(bytes(158))
    assert d["bytes"] == 158 and d["limit"] == 200 and d["segments"] == 2
    assert sum(f["length"] for f in d["fields"]) == 158
    assert all(a["offset"] + a["length"] == b["offset"] for a, b in zip(d["fields"], d["fields"][1:]))


def test_dispatch_refused_before_T_or_without_approvals(offline_ids):
    make_exam("OFF-FUTURE", 3600, offline_ids[:2])
    assert code_of(service.dispatch_sms, "OFF-FUTURE", offline_ids[:2]) == "TOO_EARLY"
    make_exam("OFF-TWO", -1, offline_ids[:2], trustees=(1, 2))
    assert code_of(service.dispatch_sms, "OFF-TWO", offline_ids[:2]) == "INSUFFICIENT_APPROVALS"


def test_dispatch_and_open(offline_ids):
    out = service.dispatch_sms("OFF-TEST", offline_ids)
    assert out["sent"] == 5 and out["max_bytes"] == 158 and out["segments_each"] == 2
    for c in offline_ids:
        assert sms_gateway.inbox(c)[0]["bytes"] == 158
    c = offline_ids[0]
    opened = service.open_from_sms(c, sms_gateway.inbox(c)[0]["id"], exam_id="OFF-TEST")
    assert opened["paper"] == json.loads(crypto.canonical_json(papers.build_paper_json(c)))


def test_attacks_on_the_channel(offline_ids):
    c, other = offline_ids[1], offline_ids[2]
    service.dispatch_sms("OFF-TEST", [c, other])
    msg = sms_gateway.inbox(c)[0]["id"]
    service.open_from_sms(c, msg, exam_id="OFF-TEST")
    assert code_of(service.open_from_sms, c, sms_gateway.replay(msg), exam_id="OFF-TEST") == "REPLAY"
    for index in (0, 20, 70, 120):
        copy = sms_gateway.replay(msg)
        sms_gateway.tamper(copy, index)
        assert code_of(service.open_from_sms, c, copy, exam_id="OFF-TEST") == "BAD_SIGNATURE", index
    assert code_of(service.open_from_sms, other, msg, exam_id="OFF-TEST") == "WRONG_TARGET"
    assert code_of(service.open_from_sms, c, payload_b64=crypto.b64e(bytes(201)), exam_id="OFF-TEST") == "PAYLOAD_TOO_LARGE"


def test_qr_png(offline_ids):
    png = service.qr_png(sms_gateway.inbox(offline_ids[0])[0]["id"])
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert Image.open(io.BytesIO(png)).size[0] > 0


def test_api(offline_ids):
    c = offline_ids[3]
    sent = client.post("/api/offline/dispatch", json={"exam_id": "OFF-TEST"}).json()
    assert sent["sent"] == 5
    inbox = client.get(f"/api/offline/inbox/{c}").json()
    assert inbox[0]["bytes"] == 158
    assert client.get(f"/api/offline/describe/{inbox[0]['id']}").json()["segments"] == 2
    assert client.get(f"/api/offline/qr/{inbox[0]['id']}.png").headers["content-type"] == "image/png"
    res = client.post(f"/api/offline/{c}/open-sms", json={"message_id": inbox[0]["id"]})
    assert res.status_code == 403 and res.json()["code"] == "WRONG_TARGET"  # the endpoint opens for the main exam
    assert client.get("/api/offline/describe/999999").status_code == 404


@pytest.mark.slow
def test_dispatch_100_offline_centres_fast(offline_ids):
    vault.provision(lock.iso_z(utcnow() - timedelta(seconds=1)))
    for j in (1, 2, 3):
        approve(j, "VTX14-EXAM-01")
    started = time.perf_counter()
    out = service.dispatch_sms()
    seconds = time.perf_counter() - started
    print(f"dispatched {out['sent']} offline bundles in {seconds:.1f} s")
    assert out["sent"] == 100 and seconds < 10
