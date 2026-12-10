"""The lock formulas from CLAUDE.md section 6, in one place so sealing and opening can never drift apart."""

from datetime import datetime

from app.core import crypto


def iso_z(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_z(text: str) -> datetime:
    """ISO 8601 with Z -> naive UTC."""
    return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)


def time_key(shared: bytes, exam_id: str, centre: int) -> bytes:
    return crypto.hkdf(shared, f"time|{exam_id}|{centre}")


def paper_key(s_c: bytes, tk_c: bytes, d_c: bytes, exam_id: str, centre: int) -> bytes:
    """K_c = HKDF(S_c || TK_c || D_c): needs the trustees, the time server and the centre device."""
    return crypto.hkdf(s_c + tk_c + d_c, f"paper|{exam_id}|{centre}", 32)


def paper_aad(exam_id: str, centre: int, paper_id: str) -> str:
    return f"{exam_id}|{centre}|{paper_id}"


def challenge_message(exam_id: str, centre: int, nonce: bytes) -> bytes:
    return b"challenge|" + exam_id.encode() + b"|" + str(centre).encode() + b"|" + nonce


def manifest_message(nonce: bytes, ct: bytes, exam_id: str, centre: int, paper_id: str) -> bytes:
    return crypto.sha256(nonce + ct) + f"|{exam_id}|{centre}|{paper_id}".encode()


def normalise_T(text: str) -> str:
    """Same rule as the time server: any ISO 8601 time -> UTC 'YYYY-MM-DDTHH:MM:SSZ'."""
    from datetime import timezone

    dt = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
