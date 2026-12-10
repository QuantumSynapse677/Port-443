"""Per-centre encrypted packages (owner: P2). Blueprint 4.2; file format in docs/schemas.md.

K = HKDF-SHA256(ikm = R || X25519(ephemeral key, centre public key),
                salt = exam id, info = "GL1|<centre>|<variant>|<not_before_min>")
Opening needs both R (rebuilt from 3 trustee shares) and the centre's private key.

    python -m vault.package --papers data/papers.json --out data/packages
"""
import argparse
from pathlib import Path

from common import config


def seal(paper: dict, centre: int, variant: int, centre_pk: bytes, release_secret: bytes,
         not_before_min: int, merkle_proof: list, authority_sk: bytes | None = None) -> bytes:
    """Encrypt one common.schemas.Paper into .glk bytes: header + AES-GCM ciphertext, with the
    header bound as associated data. When authority_sk is given, sign the header plus the
    ciphertext's SHA-256, so centres can check a package days before they can decrypt it."""
    raise NotImplementedError("P2")


def open_sealed(blob: bytes, centre_sk: bytes, release_secret: bytes) -> dict:
    """Decrypt a .glk. Raises if the release secret, the centre key or any header byte is wrong."""
    raise NotImplementedError("P2")


def package_all(papers_path: Path, out_dir: Path) -> None:
    """For every centre and variant: make a random 32-byte R, split it 3-of-5 into
    data/keys/trustee_<j>.json, write <centre>-<variant>.glk with its Merkle proof from
    data/leaves.json, log a "package" ledger entry, then forget R (trust assumption A3)."""
    raise NotImplementedError("P2")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Encrypt one package per centre and variant.")
    ap.add_argument("--papers", type=Path, default=config.DATA / "papers.json")
    ap.add_argument("--out", type=Path, default=config.PACKAGES)
    args = ap.parse_args()
    package_all(args.papers, args.out)
