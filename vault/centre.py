"""Centre side: unlock the centre key and open the paper offline (owner: P2). Blueprint 4.2.

    python -m vault.centre --package data/packages/237-0.glk --code <base64>
"""
import argparse
from getpass import getpass
from pathlib import Path


def open_paper(package_path: Path, code_text: str, pin_a: str, pin_b: str) -> dict:
    """Check the code's exam, centre, variant and time; rebuild R from its shares; unlock the
    centre key with both PINs; decrypt the package; append a "decrypt" ledger entry."""
    raise NotImplementedError("P2")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Open a centre's paper with a release code.")
    ap.add_argument("--package", type=Path, required=True)
    ap.add_argument("--code", required=True, help="Base64 release code")
    args = ap.parse_args()
    paper = open_paper(args.package, args.code, getpass("Superintendent PIN: "), getpass("Observer PIN: "))
    print(f"opened centre {paper['centre']} variant {paper['variant']}: {len(paper['items'])} questions")
