"""Shared data shapes. docs/schemas.md describes them with examples; keep the two in step."""
from typing import Literal, TypedDict


class Item(TypedDict):
    id: str              # "Q0000".."Q2999"
    topic: int           # 0..9
    setter: int          # 0..39, setter // 4 == topic
    b: float             # IRT difficulty
    a: float             # IRT discrimination
    stem: str
    options: list[str]   # 4 options in canonical order
    answer: int          # index into options


class Variant(TypedDict):
    v: int               # 0 primary, 1 backup
    items: list[str]     # 90 item ids, grouped topic by topic, 9 per topic


class CentrePapers(TypedDict):
    centre: int
    k_fp: str            # hex, the centre's secret booklet-fingerprint key
    variants: list[Variant]


class Papers(TypedDict):
    exam_id: str
    seed: str
    centres: list[CentrePapers]


class Paper(TypedDict):
    """What a package decrypts to."""
    centre: int
    variant: int
    items: list[Item]
    k_fp: str


class LedgerEntry(TypedDict):
    seq: int
    ts: str              # ISO 8601, IST
    actor: str           # "hq", "trustee-3", "centre-237", ...
    type: str            # commit | package | ack | approve | release | decrypt | print | leak_report
    data_hash: str       # SHA-256 hex of the event data
    prev_hash: str       # hash of the previous entry, 64 zeros for the first
    sig: str             # Ed25519 hex, "" until signing keys exist


class Hypothesis(TypedDict, total=False):
    kind: Literal["centre", "booklet", "setter", "bank", "mixture", "fabricated"]
    id: int | str | list[int]
    booklet: int
    p: float


class LeakReport(TypedDict):
    artifact_sha256: str
    matched: int
    unmatched: int
    hypotheses: list[Hypothesis]   # most likely first
    stage: str           # e.g. "centre-after-release", "setter-before-assembly"
    verbal: str          # leaklens.report.verbal(top p)
    timing: str          # "consistent", "impossible for centre N", "no timestamp"
    fragile_on: list[str]
    recommend: str
