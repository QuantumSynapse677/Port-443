# Shared formats

Every module reads and writes these. `common/schemas.py` holds the same shapes as Python types, and `common/config.py` holds the numbers. Tell the whole team before changing any of them.

## Files

| Path | Written by | Read by |
|---|---|---|
| `data/bank.json` | `forge.bank` (P1) | everyone |
| `data/papers.json` | `forge.assemble` (P1) | vault, ledger, leaklens |
| `data/metrics.json` | `forge.assemble` (P1) | HQ page |
| `data/leaves.json`, `data/checkpoint.json` | `ledger.commit` (P4) | `ledger.verify`, `vault.package` |
| `data/packages/<centre>-<variant>.glk` | `vault.package` (P2) | `vault.centre` |
| `data/keys/` (centre keys, trustee shares) | `vault` (P2) | `vault` only; never commit |
| `data/ledger.jsonl` | `ledger.log` (P4) | everyone |
| `samples/*.txt` | P3 | LeakLens demos |

`data/` is git-ignored. Everything in it can be regenerated with the golden-path commands in the README.

## bank.json

A list of 3,000 items. Ids run Q0000–Q2999, `setter // 4 == topic`, options are in canonical order, and `answer` indexes into them.

```json
{"id": "Q0001", "topic": 0, "setter": 0, "b": -0.42, "a": 1.10,
 "stem": "...", "options": ["...", "...", "...", "..."], "answer": 2}
```

## papers.json

`k_fp` is each centre's secret booklet-fingerprint key (32 bytes, hex). Item ids are grouped topic by topic, 9 per topic, topics in order 0–9. Variant 0 is the primary paper; variant 1 is the backup and shares no items with it.

```json
{"exam_id": "GP26S1", "seed": "…", "centres": [
  {"centre": 1, "k_fp": "…64 hex characters…", "variants": [
    {"v": 0, "items": ["Q0012", "… 90 ids"]},
    {"v": 1, "items": ["… 90 ids, none shared with v0"]}]}]}
```

## Package (`.glk`)

| Part | Content |
|---|---|
| 4 bytes | header length, big-endian |
| header | UTF-8 JSON: `exam_id`, `centre`, `variant`, `not_before_min`, `eph_pk` (hex), `nonce` (hex), `merkle_proof` (list of `[side, hex]`), `sig` |
| rest | AES-256-GCM ciphertext of the paper JSON (`common.schemas.Paper`), with the header minus `sig` as associated data |

- Key: `K = HKDF-SHA256(ikm = R || X25519(eph_sk, centre_pk), salt = exam_id, info = "GL1|<centre>|<variant>|<not_before_min>")`, where `R` is the 32-byte release secret rebuilt from 3 trustee shares.
- `sig`: Ed25519 (hex) by the authority over the header minus `sig` plus the ciphertext's SHA-256, so a centre can check its package days before it can decrypt it. Empty string until signing keys exist.

## Offline release code (112 bytes; the limit is 200)

`struct` format `!BIHBIB` for the 13-byte header, then the shares.

| Offset | Bytes | Field | Format |
|---|---|---|---|
| 0 | 1 | version | uint8, currently 1 |
| 1 | 4 | exam | uint32: first 4 bytes of SHA-256(exam_id) |
| 5 | 2 | centre | uint16 |
| 7 | 1 | variant | uint8 (0 primary, 1 backup) |
| 8 | 4 | not_before_min | uint32: minutes since 2026-01-01 00:00 IST |
| 12 | 1 | trustee bitmap | bit j−1 set when trustee j's share is included |
| 13 | 99 | shares | 3 × (uint8 trustee index + 32-byte share) |

Text form: standard Base64, 152 characters, which fits one GSM-7 SMS (160). As a QR code it fits version 7 at medium error correction.

## Ledger entry (one JSON line in `data/ledger.jsonl`)

```json
{"seq": 41, "ts": "2026-12-10T13:30:02+05:30", "actor": "trustee-3", "type": "approve",
 "data_hash": "…", "prev_hash": "…", "sig": ""}
```

- `type`: `commit`, `package`, `ack`, `approve`, `release`, `decrypt`, `print` or `leak_report`.
- Entry hash: SHA-256 of the entry's canonical JSON without `sig` (`json.dumps(..., sort_keys=True, separators=(",", ":"))`). See `ledger.log.entry_hash`.
- `prev_hash`: the previous entry's hash; 64 zeros for the first entry.

## Commitments

- Bank leaf: `"<item id>|<salt>|<canonical item JSON>"`. Salts stay secret.
- Assignment leaf: `"<exam id>|<centre>|<variant>|<SHA-256 of the item ids joined by ','>|<SHA-256 of k_fp>"`.
- Leaf hash = SHA-256(0x00 ‖ leaf); node hash = SHA-256(0x01 ‖ left ‖ right) (RFC 6962).
- Checkpoint (`data/checkpoint.json`): `{"size", "bank_root", "assignment_root", "ts", "sig"}`.
- Packages aren't in the assignment leaf because each package carries its own Merkle proof. Each package is logged as a `package` ledger entry instead.

## Leak report

```json
{"artifact_sha256": "…", "matched": 12, "unmatched": 2,
 "hypotheses": [{"kind": "booklet", "id": 237, "booklet": 41, "p": 0.94}, "…"],
 "stage": "centre-after-release", "verbal": "very likely", "timing": "consistent",
 "fragile_on": ["Q0877"], "recommend": "re-test centre 237"}
```

`kind` is one of `centre`, `booklet`, `setter`, `bank`, `mixture` or `fabricated`. `verbal` comes from `leaklens.report.verbal`:

| p at least | Phrase |
|---|---|
| 0.95 | almost certain |
| 0.80 | very likely |
| 0.55 | likely |
| 0.45 | roughly even chance |
| 0.20 | unlikely |
| 0.05 | very unlikely |
| 0 | almost no chance |
