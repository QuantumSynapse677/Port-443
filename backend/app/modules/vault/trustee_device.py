"""A simulated trustee device: signs a release approval and hands over its wrapped shares.

The shares are already encrypted under each centre's D_c, so handing them over reveals nothing.
"""

import secrets

from app.core import crypto, keystore
from app.core.models import utcnow
from app.modules.vault.lock import iso_z


class TrusteeDevice:
    def __init__(self, j: int):
        self.j = int(j)

    def approve(self, exam_id: str) -> dict:
        store = keystore.load("trustee", self.j)
        exam = store["exams"][exam_id]  # KeyError if this trustee holds nothing for the exam
        shares = {c: crypto.b64e(w) for c, w in exam["wrapped"].items()}
        payload = {"action": "RELEASE", "exam_id": exam_id, "trustee_id": self.j, "T": exam["T"],
                   "nonce": secrets.token_hex(16), "issued_at": iso_z(utcnow()),
                   "shares_digest": crypto.sha256(crypto.canonical_json(shares)).hex()}
        return {"payload": payload, "signature": crypto.sign(store["priv"], crypto.canonical_json(payload)), "shares": shares}
