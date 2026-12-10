"""Shared test helper: a main exam that is provisioned, approved and (for some centres) opened. M8 and M10 reuse it."""

from datetime import timedelta

from app.core import config
from app.core.models import utcnow
from app.modules.bank import service as bank
from app.modules.ledger import service as ledger
from app.modules.papers import service as papers
from app.modules.vault import lock, release_service
from app.modules.vault import service as vault
from app.modules.vault.centre_device import CentreDevice
from app.modules.vault.trustee_device import TrusteeDevice


def open_main_exam(provision_ids: list[int], open_ids: list[int], T: str | None = None) -> dict:
    """Provision the MAIN exam for provision_ids (T defaults to now - 1 second), approve trustees 1-3,
    then fetch and open each centre in open_ids through the real challenge path."""
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))
    ledger.ensure_committed()
    out = vault.provision(T or lock.iso_z(utcnow() - timedelta(seconds=1)), centre_ids=provision_ids)
    for j in (1, 2, 3):
        a = TrusteeDevice(j).approve(config.EXAM_ID)
        release_service.submit_approval(a["payload"], a["signature"], a["shares"])
    for c in open_ids:
        nonce, _ = release_service.issue_challenge(c)
        release_service.check_challenge(c, nonce, CentreDevice(c).answer_challenge(nonce))
        CentreDevice(c).open_bundle(release_service.build_bundle(c))
    return out
