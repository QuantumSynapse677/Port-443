"""Vault contract (P2). Fails until the vault stubs are implemented."""
import os
from itertools import combinations

import pytest

from common import config
from vault import keys, package, payload, shamir


def test_any_three_of_five_shares_rebuild_the_secret():
    secret = os.urandom(32)
    shares = shamir.split(secret, config.THRESHOLD, config.N_TRUSTEES)
    assert len(shares) == config.N_TRUSTEES and all(len(s) == 32 for _, s in shares)
    for trio in combinations(shares, 3):
        assert shamir.combine(list(trio)) == secret


def test_two_shares_do_not_rebuild_the_secret():
    secret = os.urandom(32)
    shares = shamir.split(secret)
    try:
        assert shamir.combine(shares[:2]) != secret
    except ValueError:
        pass  # refusing outright is fine too


def test_offline_code_fits_one_sms_and_round_trips():
    shares = shamir.split(os.urandom(32))[:config.THRESHOLD]
    code = payload.encode(payload.exam_number(config.EXAM_ID), 237, 0, 123456, shares)
    assert len(code) == payload.CODE_LEN <= config.MAX_OFFLINE_PAYLOAD
    assert len(payload.to_text(code)) <= 160  # one GSM-7 SMS
    fields = payload.decode(payload.from_text(payload.to_text(code)))
    assert (fields["centre"], fields["variant"], fields["not_before_min"]) == (237, 0, 123456)
    assert fields["shares"] == shares


def test_centre_key_needs_both_pins():
    sk, _ = keys.new_centre_keypair()
    blob = keys.lock_private_key(sk, "1111", "2222")
    assert keys.unlock_private_key(blob, "1111", "2222") == sk
    with pytest.raises(Exception):
        keys.unlock_private_key(blob, "1111", "9999")


def test_package_needs_both_the_release_secret_and_the_centre_key():
    sk, pk = keys.new_centre_keypair()
    other_sk, _ = keys.new_centre_keypair()
    release_secret = os.urandom(32)
    paper = {"centre": 237, "variant": 0, "items": [], "k_fp": "00" * 32}
    blob = package.seal(paper, 237, 0, pk, release_secret, 123456, [])
    assert package.open_sealed(blob, sk, release_secret) == paper
    for wrong_sk, wrong_secret in ((other_sk, release_secret), (sk, os.urandom(32))):
        with pytest.raises(Exception):
            package.open_sealed(blob, wrong_sk, wrong_secret)
