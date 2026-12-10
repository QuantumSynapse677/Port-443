"""M10 end-to-end: the demo story in-process (time server in-process, T = now + 3 seconds, 20 centres)."""

from datetime import timedelta

import pytest

from app.core.models import utcnow
from app.modules.bank import service as bank
from app.modules.ledger import service as ledger
from app.modules.papers import service as papers
from app.modules.vault import lock, service as vault
from scripts import demo_release as story


@pytest.mark.slow
def test_demo_story_end_to_end():
    bank.ensure_seeded(7)
    papers.ensure_generated(bytes(32))
    ledger.ensure_committed()
    vault.provision(lock.iso_z(utcnow() + timedelta(seconds=3)), centre_ids=list(range(1, 21)))

    assert story.step_status()["approvals"] == 0
    assert story.step_two_trustees()["code"] == "INSUFFICIENT_APPROVALS"
    assert story.step_third_trustee()["code"] == "TOO_EARLY"
    story.step_countdown()
    opened = story.step_open_all()
    assert opened["online_opened"] + opened["offline_opened"] == 20
    assert opened["sms"]["max_bytes"] == 158 and opened["sms"]["segments_each"] == 2
    printed = story.step_print()
    assert printed["verify"]["questions_checked"] == 90 and len(printed["copies"]) == 30
    assert printed["scan"]["status"] == "GENUINE"
    leak = story.step_leak()
    assert leak["verdict"] == "SINGLE_SOURCE" and leak["hypotheses"][0]["centres"] == [1]
    assert leak["seat_hint"] and leak["seat_hint"]["seat_no"] == 4
    attacks = story.step_attacks()
    assert attacks["blocked"] == attacks["total"] == 13 and attacks["control_ok"]
    assert story.step_audit()["valid"] is True
