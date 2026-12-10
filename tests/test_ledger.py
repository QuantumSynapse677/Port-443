"""Ledger contract (P4). Fails until ledger.merkle and ledger.log are implemented."""
from ledger import log, merkle


def test_inclusion_proofs_verify_and_any_edit_changes_the_root():
    leaves = [f"GP26S1|{c}|0".encode() for c in range(37)]  # an odd count on purpose
    root = merkle.root(leaves)
    for i in (0, 17, 36):
        assert merkle.verify(leaves[i], merkle.proof(leaves, i), root)
    edited = leaves.copy()
    edited[17] = b"tampered"
    assert merkle.root(edited) != root
    assert not merkle.verify(b"tampered", merkle.proof(leaves, 17), root)


def test_hash_chain_flags_the_entry_after_an_edit(tmp_path):
    path = tmp_path / "ledger.jsonl"
    for kind in ("commit", "approve", "release"):
        log.append(kind, "test", kind.encode(), path=path)
    entries = log.read(path)
    assert [e["seq"] for e in entries] == [0, 1, 2]
    assert log.check_chain(entries) == []
    entries[1]["data_hash"] = "00" * 32
    assert log.check_chain(entries) == [2]
