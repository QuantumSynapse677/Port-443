"""Verify before print: the opened paper is the system's (manifest), the one committed to this centre (ledger),
and every question carries a valid setter eSign and matches the signed text exactly."""

from app.core import audit
from app.core.errors import SecurityViolation, ViolationCode
from app.modules.bank import esign_mock
from app.modules.bank import service as bank
from app.modules.ledger import service as ledger
from app.modules.papers import service as papers
from app.modules.vault import service as vault
from app.modules.vault.centre_device import CentreDevice


def _fail(code, reason: str, detail: dict | None = None):
    exc = SecurityViolation(code, reason, detail)
    audit.record_violation("print-station", "verify", exc)
    raise exc


def _relay(fn, *args):
    """Run another module's check; re-raise its violation as the print station's own audited failure."""
    try:
        return fn(*args)
    except SecurityViolation as exc:
        _fail(exc.code, exc.reason, exc.detail)


def verify_before_print(centre_id: int) -> dict:
    try:
        paper = CentreDevice(centre_id).read_paper()
    except (SecurityViolation, KeyError, FileNotFoundError):
        _fail(ViolationCode.TOO_EARLY, "Paper not opened yet - printing starts after release.", {"centre_id": centre_id})
    _relay(vault.verify_manifest, centre_id)
    _relay(ledger.verify_centre, centre_id)
    if ledger.proof(centre_id)["paper_id"] != paper["paper_id"]:
        _fail(ViolationCode.LEDGER_MISMATCH, "The opened paper is not the one committed to this centre.", {"centre_id": centre_id})
    bank.reload_bank()
    cache = {}
    for printed in paper["questions"]:
        q = bank.get_question(printed["qid"])
        _relay(esign_mock.verify_question_signature, q, cache)
        expected = bank.render_with_values(q, papers.variant_values(centre_id, printed["qid"]))
        if expected["text"] != printed["text"] or expected["options"] != printed["options"]:
            _fail(ViolationCode.BAD_SIGNATURE, "Paper text differs from the setter-signed question.", {"question_id": printed["qid"]})
    out = {"centre_id": centre_id, "paper_id": paper["paper_id"], "manifest_ok": True, "ledger_ok": True, "esign_ok": True,
           "questions_checked": len(paper["questions"])}
    audit.log("print-station", "verify", "ok", out)
    return out
