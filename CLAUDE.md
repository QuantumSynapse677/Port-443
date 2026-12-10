# Ghost Paper — shared project spec

Read this whole file before every task. It is the contract between all modules.
If you must change anything in the "Interfaces", "API contracts" or "Data model" sections,
change this file in the same commit and say so clearly in your summary.

## 1. What we are building

VertechX 14.0 (24-hour cybersecurity hackathon), problem statement "Ghost Paper":
a secure, resilient and traceable examination paper system.

- Every centre gets its own paper, and all papers are equally fair.
- Papers stay locked until exam time T, even if insiders collude.
- Offline centres unlock with a signed message of 200 bytes or less.
- Paper assignments are committed so they cannot be changed afterwards.
- Leaks are traced to paper, centre, seat or setter, with stated uncertainty.
- Setters eSign every question (mock Aadhaar eSign), so a print station can prove where content came from.

## 2. Fixed numbers (from the problem statement — never change these)

`backend/app/core/config.py` holds these as constants:

| Constant | Value |
|---|---|
| EXAM_ID | "VTX14-EXAM-01" |
| N_CENTRES | 500 |
| OFFLINE_FRACTION | 0.20 (exactly 100 offline centres) |
| N_QUESTIONS | 3000 |
| N_TOPICS | 10 (300 questions per topic) |
| N_SETTERS | 40 |
| ITEMS_PER_SETTER | 75 |
| PAPER_SIZE | 90 |
| PER_TOPIC | 9 |
| MAX_PER_SETTER_IN_PAPER | 6 |
| FAIRNESS_THETAS | (-1.0, 0.0, 1.0) |
| MAX_SCORE_SPREAD | 0.5 |
| N_TRUSTEES | 5 |
| TRUSTEE_THRESHOLD | 3 |
| MAX_OFFLINE_PAYLOAD_BYTES | 200 |
| LEAK_MIN_Q, LEAK_MAX_Q | 20, 90 |
| LEAK_MAX_SOURCES | 3 |
| LEAK_MAX_EDIT_FRACTION | 0.10 (of words) |
| LEAK_MAX_DECOY_FRACTION | 0.20 (of items) |

Fairness model (1PL / Rasch): P(correct) = 1 / (1 + exp(-(theta - b))).
Expected score of paper p at ability theta: E_p(theta) = sum over its questions of P(correct).
Requirement: for each theta in FAIRNESS_THETAS, max_p E_p(theta) - min_p E_p(theta) <= 0.5.

Our own design limits (tunable, also in config.py):

| Constant | Value | Why |
|---|---|---|
| MAX_PAIR_SETTER_IN_PAPER | 10 | Limits two colluding setters |
| MAX_TRIPLE_SETTER_IN_PAPER | 14 | Limits three colluding setters |
| MAX_PAPER_OVERLAP | 12 | Questions shared by any two papers; keeps leaks traceable |
| MAX_QUESTION_EXPOSURE | 25 | Papers any one question may appear in |
| NUMERIC_TEMPLATE_FRACTION | 0.20 | Share of questions that are numeric templates |
| APPROVAL_MAX_AGE_SECONDS | 3600 | Trustee approvals older than this are rejected |
| OTP_TTL_SECONDS | 300 | Mock eSign OTP lifetime |
| CERT_TTL_SECONDS | 900 | Mock eSign certificate lifetime |

## 3. Trust assumptions (these go on a pitch slide)

1. The time server is honest and never releases its private key for time T before T. It publishes the matching public key in advance, so nobody needs anything from it before T. Upgrade path: drand tlock (a decentralised beacon built on the same idea).
2. Provisioning (paper generation and key setup) is a trusted one-time step. Paper plaintext and per-centre time keys exist briefly in memory there; they are never written to disk unencrypted.
3. Trustees alone cannot open papers, even all 5 together with every centre, because they lack the time server's private key for T.
4. The time server alone cannot open papers: it lacks trustee shares, centre secrets and the sealed files on centre devices.
5. The SMS gateway is untrusted. The release bundle is signed and useless without the centre device secret.
6. The centre device secret D_c is escrowed with the exam authority for post-exam forensics only.

## 4. Architecture

- `backend/` — FastAPI app on port 8000. Every module is a router under `/api`.
- `backend/timeserver/` — a separate FastAPI app on port 8001 (a separate trust domain). Same venv.
- `frontend/` — React + Vite + Tailwind CSS v4 on port 5173. Vite proxies `/api` to 8000.
- Database: SQLite at `backend/data/ghost.db` via SQLAlchemy 2.x.
- Simulated devices: setter, trustee, centre, printer and time-server "devices" are Python classes whose secrets live in
  `backend/keystore/<role>/<id>.json` (gitignored). Secrets never go into the server database or logs.
  The database holds public keys, ciphertext, signatures and public records only.

## 5. Folder layout

```
port-443/   (repo root)
  CLAUDE.md
  backend/
    app/
      main.py                 # creates app, includes every router, SecurityViolation handler
      core/                   # M0
        config.py db.py models.py schemas.py crypto.py merkle.py keystore.py audit.py errors.py
      modules/
        bank/      generator.py esign_mock.py service.py router.py        # M1
        papers/    generator.py fairness.py variants.py service.py router.py   # M2
        vault/     provision.py shamir_util.py trustee_device.py release_service.py
                   centre_device.py timeclient.py service.py router.py    # M3
        offline/   payload.py sms_gateway.py service.py router.py         # M4
        ledger/    service.py router.py                                   # M4
        printing/  shuffle.py qr.py pdf.py service.py router.py           # M5
        trace/     parse.py match.py numbers.py attribute.py seat.py ocr.py service.py router.py  # M6
        benchmark/ leakgen.py service.py router.py                        # M7
        attacks/   catalog.py service.py router.py                        # M8
    timeserver/main.py        # M3
    scripts/demo_setup.py     # M10
    tests/                    # test_<module>.py per module
    data/                     # generated files (gitignored except tests/fixtures)
    keystore/                 # simulated device secrets (gitignored)
  frontend/                   # M9
    src/api/client.js src/mocks/ src/pages/ src/components/
```

## 6. Lock design (how a paper is sealed and opened)

For each centre c:

- D_c: 16-byte centre device secret, plus a device Ed25519 key pair. Secret in `keystore/centre/<c>.json`; public key in the DB.
- S_c: 16-byte secret, split with Shamir 3-of-5 (PyCryptodome `Crypto.Protocol.SecretSharing.Shamir`, indices 1..5).
  Each share is wrapped at provisioning: w_cj = s_cj XOR HKDF(D_c, info=f"wrap|{exam}|{c}|{j}")[:16].
  Trustee j stores w_cj for every centre in `keystore/trustee/<j>.json`. Raw S_c and raw shares are discarded.
- Time key pair: for each (exam, T) the time server holds an X25519 key pair. `pk_T` is public from the start; `sk_T` (32 bytes) is returned only when now >= T.
- TK_c: a random 16-byte time key per centre, sealed to the future at provisioning:
  time_ct_c = AES-GCM(HKDF(X25519(eph_priv, pk_T), info=f"time|{exam}|{c}"), TK_c), stored with eph_pub on the centre device.
  Opening it needs `sk_T`, so it cannot be opened before T. The provisioner discards TK_c.
- K_c = HKDF(S_c || TK_c || D_c, info=f"paper|{exam}|{c}", length=32).
- Paper ciphertext = AES-256-GCM(K_c, canonical_json(paper), aad=f"{exam}|{c}|{paper_id}").
- Before the exam each simulated centre device holds, in `keystore/centre/<c>.json`: D_c, its device key pair, the paper
  ciphertext and nonce, eph_pub, time_ct_c, pk_T, the release service's public key and its last-seen counter.
  The DB keeps a copy of the paper ciphertext and manifest for the print station.
- Manifest = system Ed25519 signature over sha256(ciphertext) || exam || c || paper_id. The print station checks it.

Release bundle — identical for online and offline centres, 158 bytes, big-endian:

| Field | Bytes |
|---|---|
| version (u8, = 1) | 1 |
| exam_no (u32) | 4 |
| centre_id (u16) | 2 |
| counter (u32, strictly increasing per centre) | 4 |
| 3 x (trustee_index u8 + wrapped share 16) | 51 |
| sk_T (time server private key for T) | 32 |
| Ed25519 signature by the release service over all bytes above | 64 |
| **Total** | **158** (limit 200) |

Implementation details (M3):
- Manifest message = sha256(paper_nonce || paper_ct) || f'|{exam_id}|{c}|{paper_id}' (UTF-8), signed with keystore system/manifest.
- exam_no = int.from_bytes(sha256(exam_id)[:4], 'big'). Body is struct '>BIHI' + 3 x '>B16s' + sk_T (94 bytes); bundle = body + 64-byte signature
  by keystore system/release (`offline.payload.encode/decode`; decode raises PAYLOAD_TOO_LARGE above 200 bytes and BAD_SIGNATURE if malformed).
- Time key: sk_T = hkdf(master, f'timekey|{exam_id}|{T}') on the time server; T is normalised to 'YYYY-MM-DDTHH:MM:SSZ'.
  KEK for TK_c = hkdf(X25519(eph_priv, pk_T), f'time|{exam_id}|{c}'), aad f'time|{exam_id}|{c}'. Paper aad f'{exam_id}|{c}|{paper_id}'.
- Keystore layout is per exam: centre/<c> = {device: {d, dev_priv, dev_pub, release_pub}, exams: {exam_id: {T, paper_id, paper_nonce,
  paper_ct, eph_pub, time_nonce, time_ct, pk_T, last_counter}}}; after opening the entry also keeps k_c and opened_at (the centre's
  own store; the exam has started). trustee/<j> = {priv, pub, exams: {exam_id: {T, wrapped: {centre: w_cj}}}}. Approved shares pool:
  system/pool_<exam_id>. Counters of non-main exams: system/counters_<exam_id> (the main exam uses release_counters).
- Challenge message = b'challenge|' + exam_id + b'|' + str(c) + b'|' + nonce, signed by the centre device key (nonce 32 bytes, 120 s, single use).

Centre device checks, in order: signature (BAD_SIGNATURE), exam and centre match (WRONG_TARGET),
counter greater than last seen (REPLAY), sk_T matches the pk_T stored on the device (BAD_CREDENTIAL),
then opens TK_c, unwraps shares with D_c, combines S_c, derives K_c, decrypts (DECRYPT_FAILED on failure).
Online centres fetch the bundle over HTTPS after a challenge-response signed with the device key (BAD_CREDENTIAL).
Offline centres receive the same bytes from the mock SMS gateway.

## 7. Data model (SQLAlchemy, `core/models.py`)

- `setters(id, name, vid_token, created_at)` — never store an Aadhaar number; `vid_token` is a random token.
- `esign_certs(id, setter_id, pub, issued_at, expires_at, issuer_sig)`
- `questions(id, topic, setter_id, text, options_json, answer_index, difficulty_b, is_template, template_json, content_hash, signature, cert_id, signed_at, status)`
- `centres(id, name, lat, lon, online, device_pub, status)` — status: `sealed` | `released` | `opened`
- `papers(id, exam_id, seed_commitment, created_at)` — no question list here
- `sealed_papers(centre_id, paper_id, nonce, ciphertext, manifest_sig)`
- `trustees(id, name, pub)`
- `approvals(id, exam_id, trustee_id, nonce, issued_at, payload, signature, accepted)`
- `release_counters(centre_id, last_counter)` — server side; the centre device keeps its own last-seen counter
- `sms_messages(id, centre_id, payload, bytes, sent_at)`
- `ledger(exam_id, root, signature, committed_at)` and `ledger_leaves(centre_id, paper_id, salt, leaf_hash, leaf_index)`
- `copies(copy_id, centre_id, seat_no, created_at)` and `receipts(id, printer_id, copy_ids_json, signature, created_at)`
- `audit_log(seq, ts, actor, action, outcome, detail_json, prev_hash, hash)`

Every datetime column is naive UTC. Create them only with `core.models.utcnow()` and compare against `utcnow()`.

Forensic index (which questions are in which paper, and the centre-to-paper map) is written by M2 to
`data/forensic_index.bin`, encrypted with the system forensic key. Read it only through `papers.service.forensic_index()`.

## 8. Python interfaces (import these; do not reimplement)

### core (M0)
- `core.config` — constants above, `DEMO_MODE` (env, default true), paths.
- `core.db` — `engine`, `SessionLocal`, `get_db()` FastAPI dependency, `init_db()`.
- `core.crypto` — `rand_bytes(n)`, `new_ed25519() -> (priv: bytes, pub: bytes)`, `sign(priv, msg) -> bytes`,
  `new_x25519() -> (priv: bytes, pub: bytes)`, `x25519_pub(priv) -> bytes`, `x25519_shared(priv, pub) -> bytes`,
  `ed25519_pub(priv) -> bytes`, `verify(pub, msg, sig) -> bool` (never raises), `aead_encrypt(key, plaintext, aad) -> (nonce, ct)`,
  `aead_decrypt(key, nonce, ct, aad) -> bytes` (raises DECRYPT_FAILED), `hkdf(ikm, info: str, length=32)`,
  `hmac256(key, msg)`, `sha256(data)`, `canonical_json(obj) -> bytes` (sorted keys, no spaces, UTF-8; bytes become base64,
  datetimes ISO 8601), `b64e`, `b64d`. AAD, messages and info labels accept str or bytes.
- `core.merkle` — `build(leaves: list[bytes]) -> MerkleTree` (`.root`, `.size`), `proof(tree, i) -> list[tuple[bytes, bool]]`
  (each item is `(sibling_hash, sibling_is_left)`), `verify(leaf, proof, root) -> bool`, `leaf_hash`, `node_hash`.
  Leaf hash = sha256(0x00 || leaf), node = sha256(0x01 || left || right). An odd node is promoted, not duplicated.
- `core.keystore` — `save(role, id, data: dict)`, `load(role, id) -> dict`, `exists(role, id)`, `path(role, id)`.
  bytes values round-trip automatically. Ids may use letters, digits, `_` and `-` only.
- `core.models.utcnow()` — the only way to create datetimes for the DB (naive UTC).
- `core.audit` — `log(actor, action, outcome, detail: dict) -> int` (seq), `record_violation(actor, action, exc) -> int`
  (audits a SecurityViolation once and stores the seq on `exc.audit_seq`), `recent(limit)`, `verify_chain() -> bool`,
  `chain_status() -> dict`. Code called outside HTTP (for example by the attack console) should call `record_violation`
  before raising; the API handler then does not log it a second time.
- `core.errors` — `SecurityViolation(code, reason, detail=None)`. Codes:
  BAD_SIGNATURE, UNSIGNED_CONTENT, CERT_EXPIRED, BAD_OTP, TOO_EARLY, INSUFFICIENT_APPROVALS, NONCE_REUSED,
  STALE_APPROVAL, UNKNOWN_TRUSTEE, BAD_CREDENTIAL, REPLAY, WRONG_TARGET, PAYLOAD_TOO_LARGE, DECRYPT_FAILED,
  LEDGER_MISMATCH, MANIFEST_MISMATCH, UNKNOWN_COPY, DUPLICATE_COPY.
  `main.py` handler returns HTTP 403 `{"blocked": true, "code", "reason", "detail"}` and writes an audit entry (outcome "blocked").

### modules
- `bank.generator.generate(seed: int = 7) -> list[dict]` — writes `data/bank.json` (byte-identical per seed; list sorted by id with
  keys id, topic, topic_name, setter_id, text, options, answer_index, difficulty_b, is_template, template) and
  `data/bank_meta.json` (max_cosine, rounds, seconds, setters). `template` is null or
  `{kind, frame, context, params: {name: [values]}, defaults: {name: value}}`.
- `bank.service` — `seed_bank(seed=7, reset=False) -> dict` (idempotent; reset only in DEMO_MODE), `ensure_seeded(seed=7)`
  (call this in other modules' tests), `load_bank() -> list[dict]` (accepted questions in the bank.json shape plus `status`,
  `content_hash` (hex), `signature_b64`, `cert_id`, `signed_at`; cached), `get_question(qid) -> dict` (KeyError if unknown),
  `render_with_values(q, values) -> {qid, topic, text, options}` (no answer; values must be allowed by the template),
  `render_question(qid, centre_id) -> dict` (uses `papers.service.variant_values`, defaults while M2 is missing)
- `bank.esign_mock` — `content_hash(q) -> str` = sha256 hex of canonical_json of
  {setter_id, topic, text, options, answer_index, difficulty_b, template} (binds the setter id);
  `request_otp(setter_id) -> {txn_id, expires_at, demo_otp}`; `sign_with_otp(txn_id, otp, doc_hash) -> {signature_b64, signed_at, cert}`;
  `sign_batch_with_otp(txn_id, otp, doc_hashes) -> {signatures: [{doc_hash, signature_b64, signed_at}], cert}`;
  `verify_question_signature(q, cert_cache=None) -> None` (raises UNSIGNED_CONTENT, BAD_SIGNATURE or CERT_EXPIRED and audits it;
  accepts a Question row or a `load_bank()` dict; pass one dict as `cert_cache` when verifying a batch).
  The signature is Ed25519 over canonical_json({doc_hash, signed_at, cert_id}) with a one-time key certified by the mock ESP.
- `papers.service` — `eligible_questions()` (accepted questions whose eSign verifies; failures excluded and audited),
  `generate_all(seed: bytes | None = None, force=False) -> report` (refuses with HTTP 409 once papers are sealed, unless
  force and DEMO_MODE; a fixed seed only in DEMO_MODE), `ensure_generated(seed=None)` (other modules' tests call
  `ensure_generated(bytes(32))`), `get_report()`, `fairness_report(n_curves=20)`, `reproduce(seed_hex) -> {seed_commitment_ok, matches}`
  (in memory only), `forensic_index() -> {exam_id, seed_commitment, papers: {pid: [qids by topic, id]}, assignment: {centre: pid},
  variants: {qid: {centre: values}}}` (int centre keys; DECRYPT_FAILED on a wrong key), `variant_values(centre_id, qid) -> dict`
  ({} for non-templates, KeyError if qid is not in that centre's paper), `build_paper_json(centre_id) -> {exam_id, paper_id,
  centre_id, questions: [{qid, topic, text, options}]}` (centre's numbers, no answers, canonical order).
  Seed: 32 random bytes; commitment = sha256(seed).hex(); seed kept in keystore system/paper_seed. Selection RNG =
  default_rng(int(hmac256(seed, 'paper-gen')[:16])). Assignment = Fisher-Yates keyed by hmac256(seed, 'assignment'),
  j = int(hmac256(key, f'assign|{i}')[:8]) % (i + 1); centre c gets perm[c - 1]. Same seed and bank -> identical papers and assignment.
  Variants: combos exclude the defaults, ordered by hmac256(variant_key, f'{qid}|{combo json}'), centres by hmac256(variant_key, f'{qid}|{c}').
- `bank.service.reload_bank()` — `load_bank()` after dropping the cache (sees direct database changes).
- `vault.service` — `provision(T_iso, exam_id=EXAM_ID, centre_ids=None) -> {exam_id, T, sealed, pk_T_b64, seconds}` (409 before papers exist),
  `ensure_provisioned(minutes_from_now=5)` (other modules' tests), `release_status(exam_id) -> {exam_id, T, now, seconds_to_T, approvals,
  threshold, approved_trustees, time_key_available, sealed, released, opened, online_total, offline_total}`,
  `verify_manifest(centre_id) -> None` (raises MANIFEST_MISMATCH), `forensic_key(centre_id, exam_id=EXAM_ID) -> K_c` (TOO_EARLY before T;
  uses trustees 1-3 and the escrowed D_c; changes no counters), `seat_key(centre_id) -> hkdf(K_c, 'seat-shuffle')`,
  `list_trustees()`, `dashboard_centres()`
- `vault.centres` — `ensure_centres()` (500 centres, 100 offline, 30 cities), `ensure_trustees()`, `system_keypair(name) -> {priv, pub}`
- `vault.timeclient` — `fetch_pubkey(exam_id, T) -> bytes`, `fetch_secret(exam_id, T) -> bytes` (TOO_EARLY / BAD_CREDENTIAL),
  `server_now() -> datetime`; pins the time server key in system/timeserver_pin (BAD_SIGNATURE on mismatch);
  `TimeServerUnavailable` -> HTTP 503. `GHOST_TIMESERVER_URL=inprocess` runs the time server inside the process (tests).
- `vault.trustee_device.TrusteeDevice(j).approve(exam_id) -> {payload, signature, shares}` (payload: action, exam_id, trustee_id, T,
  nonce, issued_at, shares_digest = sha256(canonical_json(shares)))
- `vault.release_service` — `submit_approval(payload, signature, shares=None) -> {accepted, approvals}` (checks: UNKNOWN_TRUSTEE,
  BAD_SIGNATURE, STALE_APPROVAL (exam/T, age), NONCE_REUSED, BAD_SIGNATURE (shares digest)), `approvals(exam_id) -> [trustee ids]`,
  `build_bundle(centre_id, exam_id=EXAM_ID) -> bytes` (INSUFFICIENT_APPROVALS, TOO_EARLY), `issue_challenge(c, exam_id) -> (nonce, expires_at)`,
  `check_challenge(c, nonce, signature, exam_id)` (BAD_CREDENTIAL)
- `vault.centre_device.CentreDevice(c, exam_id=EXAM_ID)` — `create(c, release_pub)`, `answer_challenge(nonce) -> bytes`,
  `open_bundle(bundle) -> dict` (BAD_SIGNATURE, WRONG_TARGET, REPLAY, BAD_CREDENTIAL, DECRYPT_FAILED, in that order), `read_paper() -> dict`
- `offline.payload` — `encode(fields, release_priv) -> bytes`, `decode(bundle) -> {version, exam_no, centre_id, counter, shares, sk_t,
  body, signature}`, `exam_no(exam_id)`, `describe(bundle) -> {bytes, limit: 200, segments, fields: [{name, offset, length, hex}]}`
  (segments = 1 up to 140 bytes, else ceil(bytes / 134); 2 for 158)
- `offline.sms_gateway` (mock, untrusted) — `send(centre_id, payload) -> message_id`, `inbox(centre_id)` (newest first), `get(message_id)`;
  attacker functions for the attack console only: `tamper(message_id, byte_index, xor=0x01)`, `replay(message_id) -> new id`
- `offline.service` — `dispatch_sms(exam_id=EXAM_ID, centre_ids=None) -> {sent, max_bytes, segments_each, centre_ids}` (default: the
  exam's offline centres; INSUFFICIENT_APPROVALS / TOO_EARLY propagate), `open_from_sms(centre_id, message_id=None, payload_b64=None,
  exam_id=EXAM_ID) -> {paper_id, n_questions, opened_at, paper?}` (CentreDevice.open_bundle, same checks), `qr_png(message_id) -> bytes`
- `ledger.service` — `commit(exam_id=EXAM_ID) -> {exam_id, root_hex, signature_b64, committed_at, leaves}` (LedgerConflict -> 409 on a
  second commit), `ensure_committed()`, `get_ledger()`, `proof(centre_id) -> {exam_id, centre_id, paper_id, salt_b64, leaf_index,
  proof: [{sibling_hex, sibling_is_left}], root_hex, signature_b64}`, `verify(proof_obj) -> True`, `verify_centre(centre_id) -> True`
  (rebuilds the whole tree from leaf fields; checks the sealed paper), `verify_all() -> {valid, checked, bad}` (never raises).
  Failures raise LEDGER_MISMATCH. Leaf = canonical_json({exam_id, centre_id, paper_id, salt}); root signed over
  b'ledger|' + exam_id + b'|' + root with keystore system/ledger; root published in data/ledger_root.json and copied into every
  trustee keystore under `ledger_roots: {exam_id: root_hex}`.
- `printing.service` — `verify_before_print(centre_id) -> {centre_id, paper_id, manifest_ok, ledger_ok, esign_ok, questions_checked}`
  (TOO_EARLY if not opened, MANIFEST_MISMATCH, LEDGER_MISMATCH, BAD_SIGNATURE if any printed question differs from the setter-signed
  one; audited as 'print-station'), `make_copies(centre_id, seats) -> [copy_id]` (verifies first; idempotent; copy_id f'{c:03d}-{seat:03d}'),
  `list_copies(c)`, `seat_layout(c, seat) -> [{qid, option_order}]`, `seat_order(c, seat) -> [qid]`, `seat_orders(c, n_seats)` (one key
  derivation; used by the tracer), `render_pdf(copy_id) -> bytes` (never stored), `qr_png(copy_id, page) -> bytes`,
  `verify_qr(qr, scanned_at_seat=None) -> {status, copy_id, centre_id, seat_no, page, reason}` (never raises; audits violations),
  `sign_receipt(printer_id, copy_ids) -> {receipt_id, signature_b64, printed_at, printer_pub_b64}`, `verify_receipt(receipt_id) -> bool`.
  Seat shuffle: Fisher-Yates with j = int(hmac256(seat_key, f'{label}|{i}')[:8]) % (i + 1); labels f'seat|{seat}' and f'opt|{seat}|{qid}'.
  Page QR: version u8 | exam_no u32 | centre u16 | seat u16 | page u8 | sha256(page text)[:16] | Ed25519 signature by the centre device
  key (90 bytes, 120 base64url characters). Printer keys: keystore printer/<printer_id>.
- `trace.service` — `trace_text(text) -> TraceResult dict`, `trace_items(items, embeddings=None) -> TraceResult dict` (items from
  `trace.parse.parse(text)`; pass precomputed item embeddings to batch many leaks), `trace_image(image_bytes) -> {ocr_text, result}`
  (ValueError for files over 10 MB or not PNG/JPEG). Every call is audited without the leak text.
- `trace.index.reload()` — drop the tracer's caches after re-seeding the bank or regenerating papers.
- `trace.synth.make_leak(kind, rng, n=None, edit=0.0, decoy=0.0, keep_order=True, ocr_noise=0.0) -> (text, truth)`; kind is single,
  mixed2, mixed3, setter or fabricated; truth = {kind, papers, centres, setter, n, edit, decoy, order_kept, decoy_sources}.
  Helpers: `render_question(qid, centre)`, `render_text(items)`, `invented(rng)`, `edit_words`, `add_ocr_noise`.
- Tracer settings (env GHOST_TRACE_<NAME>, read at call time): ACCEPT_THRESHOLD (else data/trace_calibration.json, else 0.55), EPSILON,
  NUMERIC_KAPPA, COMPLEXITY_PENALTY, TOP_SINGLE/PAIR/TRIPLE, FABRICATED_MATCH_FRACTION, MIN_CONFIDENCE, SEAT_TAU_MIN/GAP,
  SEATS_PER_CENTRE, MIX_MIN_SHARE (0.25; each paper of a mixture must explain this share alone); GHOST_TRACE_EMBEDDINGS auto/on/off;
  GHOST_INVESTIGATOR_TOKEN (default demo-investigator). Calibrate: `python -m app.modules.trace.calibrate --n 400 --seed 3`.
- `benchmark.service` — `start(n=1000, seed=7) -> {job_id, status}` (background thread, one job at a time), `status()`, `results()`,
  `run(n, seed)` (synchronous; writes `data/benchmark_results.json`); `benchmark.leakgen.generate_suite(n, seed)`; `benchmark.metrics.*`.
  CLI: `python -m app.modules.benchmark.service --n 1000 --seed 7`
- `attacks.service` — `list_attacks() -> [{id, title, description, category, expected_code}]`, `preconditions() -> {ready, missing}`,
  `run_attack(attack_id) -> AttackResult` (sandbox copy of data and keystore, subprocess `python -m app.modules.attacks.runner <id>`
  with GHOST_TIMESERVER_URL=inprocess, one entry in the MAIN audit log, sandbox always destroyed; a runner crash is reported as not
  blocked), `run_all(max_workers=4) -> {results, blocked, total, control_ok, seconds}`. 13 attacks plus the control legit_release.

## 9. API contracts (all JSON, prefix /api)

Blocked responses always: 403 `{"blocked": true, "code", "reason", "detail"}`.

Core
- `GET /api/health` → `{"ok": true, "modules": [names of loaded module routers]}`
- `GET /api/audit?limit=50` → `[{"seq","ts","actor","action","outcome","detail","hash"}]` (newest first)
- `GET /api/audit/verify` → `{"valid": bool, "entries": int, "first_bad_seq": int | null}`

Module routers: each module puts a FastAPI `router = APIRouter(prefix="/api", tags=["<module>"])` in
`app/modules/<name>/router.py`. `main.py` loads every router it finds, so you do not edit `main.py` to register yours.

M1 bank and eSign
- `POST /api/bank/seed` `{"seed": 7, "reset": false}` → `{"questions", "setters", "templates", "max_cosine", "seconds"}`
- `GET /api/bank/stats` → `{"questions", "setters", "templates", "signed", "max_cosine", "per_topic": [{"topic","name","count","setters"}],
  "per_setter": [{"setter_id","count","topics"}], "difficulty": {"mean","sd"}}`
- `GET /api/bank/setters` → `[{"id","name","topics","vid_hint","questions"}]`
- `GET /api/bank/questions?topic=&setter=&limit=20&offset=0` → `{"items": [{"id","topic","setter_id","difficulty_b","is_template","status","signed","preview"}], "total"}`
  (never options or answers; preview, the first 60 characters, only in DEMO_MODE)
- `POST /api/esign/hash` `{"question"}` → `{"doc_hash"}`
- `POST /api/esign/otp` `{"setter_id"}` → `{"txn_id", "expires_at", "demo_otp"}` (demo_otp only in DEMO_MODE, else null)
- `POST /api/esign/sign` `{"txn_id", "otp", "doc_hash"}` → `{"signature_b64", "signed_at", "cert": {"cert_id","setter_id","pub_b64","issued_at","expires_at","issuer","issuer_sig_b64"}}`
- `GET /api/esign/certs/{cert_id}` → the certificate above (public data)
- `POST /api/questions/submit` `{"question": {"setter_id","topic","text","options","answer_index","difficulty_b"}, "signature_b64", "cert_id", "signed_at"}`
  → `{"question_id", "status": "accepted"}` (ids from Q3001)
- `GET /api/questions/{qid}/verify` → `{"valid": true, "setter_id", "cert_id", "signed_at"}` or 403 blocked
- All datetimes are ISO 8601 strings ending in Z.

M2 papers
- `POST /api/papers/generate` `{"seed_hex"?: DEMO only, "force"?: DEMO only}` → report `{"papers", "seed_commitment",
  "fairness": {"-1.0": {"min","max","spread","target"}, "0.0": {...}, "1.0": {...}}, "max_overlap", "mean_overlap",
  "max_setter_in_paper", "max_pair", "max_triple", "exposure": {"min","max","mean"}, "excluded_questions", "restarts",
  "seconds", "generated_at"}` (409 once sealed)
- `GET /api/papers/report` → the report, or 404 before generation
- `GET /api/papers/fairness` → `{"thetas": [-1, 0, 1], "target": {...}, "spread": {...}, "band": 0.25, "curves": [{"paper_id", "points": [{"theta","expected"}]}]}`
  (20 evenly spaced papers, theta -3 to 3 in steps of 0.25)
- `POST /api/papers/reproduce` `{"seed_hex"}` → `{"seed_commitment_ok", "matches"}`

M3 vault and release
- `POST /api/vault/provision` `{"exam_time_iso"}` or `{"minutes_from_now"}` (DEMO_MODE) → `{"exam_id", "T", "sealed", "pk_T_b64", "seconds"}`
- `GET /api/release/status` → release_status()
- `GET /api/trustees` → `[{"id","name","pub_b64","approved"}]`
- `POST /api/trustees/{j}/approve` → `{"accepted": true, "approvals": int}` (the simulated trustee device signs)
- `POST /api/trustees/approve-raw` `{"payload": {...}, "signature_b64", "shares"?}` → same (used by the attack console)
- `GET /api/centres/{c}/challenge` → `{"nonce_b64", "expires_at"}`
- `POST /api/centres/{c}/fetch` `{"nonce_b64", "signature_b64"}` → `{"bundle_b64", "bytes", "counter"}`
- `POST /api/centres/{c}/open` `{"bundle_b64"}` → `{"paper_id", "n_questions", "opened_at", "paper"?}` (paper only in DEMO_MODE)
- `POST /api/centres/{c}/release-and-open` (DEMO_MODE) → same shape as open
- `GET /api/dashboard/centres` → `[{"id","name","lat","lon","online","status"}]`
- `GET /api/vault/manifest/{c}` → `{"manifest_ok": true}` or 403 MANIFEST_MISMATCH
- Time server not running → HTTP 503 with the start command. Missing preconditions → 409.
- Time server (port 8001): `GET /time/identity` → `{"pub_b64"}`; `GET /time/now` → `{"type":"now","now","sig_b64"}`;
  `GET /time/pubkey?exam_id=&T=` → `{"type":"pubkey","exam_id","T","pk_b64","sig_b64"}` (any time);
  `GET /time/key?exam_id=&T=` → 403 TOO_EARLY `{"blocked","code","reason","detail": {"T","now"}}` before T, else
  `{"type":"key","exam_id","T","sk_b64","sig_b64"}`; `POST /time/admin/schedule` `{"exam_id","T"}` (DEMO_MODE only, display only);
  `GET /time/schedule` → `[{"exam_id","T","seconds_to_T"}]`. Signatures are Ed25519 over canonical_json of the other fields.

M4 offline and ledger
- `POST /api/offline/dispatch` `{"exam_id"?}` → `{"sent", "max_bytes", "segments_each", "centre_ids"}`
- `GET /api/offline/inbox/{c}` → `[{"id","received_at","bytes","payload_b64"}]` (newest first)
- `GET /api/offline/describe/{message_id}` → describe()
- `GET /api/offline/qr/{message_id}.png` → image/png (the raw bundle as a QR code)
- `POST /api/offline/{c}/open-sms` `{"message_id"}` or `{"payload_b64"}` → `{"paper_id","n_questions","opened_at","paper"?}` (paper only in DEMO_MODE)
- `POST /api/ledger/commit` → `{"exam_id","root_hex","signature_b64","committed_at","leaves"}` (409 if already committed)
- `GET /api/ledger` → the same plus `ledger_pub_b64`, or 404
- `GET /api/ledger/proof/{c}` → the proof object above
- `POST /api/ledger/verify` `{proof object}` → `{"valid": true}` or 403 LEDGER_MISMATCH
- `GET /api/ledger/verify-all` → `{"valid","checked","bad"}`

M5 printing and QR
- `GET /api/print/{c}/verify` → verify_before_print()
- `POST /api/print/{c}/copies` `{"seats": 30}` → `{"copy_ids": [...]}`
- `GET /api/print/{c}/copies` → `[{"copy_id","seat_no"}]`
- `GET /api/print/copy/{copy_id}.pdf` → application/pdf (inline)
- `GET /api/print/copy/{copy_id}/qr/{page}.png` → image/png
- `POST /api/print/receipt` `{"printer_id","copy_ids"}` → `{"receipt_id","signature_b64","printed_at","printer_pub_b64"}`
- `GET /api/print/receipt/{receipt_id}/verify` → `{"valid"}`
- `POST /api/scan/verify` `{"qr", "scanned_at_seat"?}` → `{"status": "GENUINE"|"TAMPERED"|"UNKNOWN"|"DUPLICATE", "copy_id","centre_id","seat_no","page","reason"}`

M6 trace (every call needs the header `X-Investigator-Token`, else 403 BAD_CREDENTIAL)
- `POST /api/trace/text` `{"text"}` → TraceResult
- `POST /api/trace/image` multipart `file` (PNG or JPEG, max 10 MB, else 400) → `{"ocr_text", "result": TraceResult}`
- `POST /api/trace/sample` `{"kind", "seed"?}` (DEMO_MODE) → `{"text", "truth"}` (make_leak with edit 0.05, decoy 0.10)

M7 benchmark
- `POST /api/benchmark/run` `{"n": 1000, "seed": 7}` → `{"job_id", "status": "running"}` (background; 409 while one is running)
- `GET /api/benchmark/status` → `{"status": "idle"|"running"|"done"|"failed", "done", "total", "started_at", "error"?}`
- `GET /api/benchmark/results` → the results JSON, or 404

M8 attacks
- `GET /api/attacks` → `[{"id","title","description","category","expected_code"}]`
- `GET /api/attacks/preconditions` → `{"ready", "missing"}`
- `POST /api/attacks/{id}/run` → AttackResult (409 until the demo state is ready)
- `POST /api/attacks/run-all` → `{"results": [AttackResult], "blocked", "total", "control_ok", "seconds"}`

### TraceResult
```json
{
  "verdict": "SINGLE_SOURCE | MIXED_SOURCE | SETTER_MEMORY | FABRICATED | INCONCLUSIVE",
  "confidence": 0.0,
  "n_items": 0, "n_matched": 0, "n_unmatched": 0, "decoy_estimate": 0.0,
  "matches": [{"leak_index": 0, "question_id": "Q0001", "score": 0.0, "method": "tfidf|fuzzy|embedding", "numbers": [], "numeric_centres": []}],
  "hypotheses": [{"papers": ["P0001"], "centres": [1], "log_score": 0.0, "confidence": 0.0, "explained": 0}],
  "setter_suspects": [{"setter_id": "S01", "share": 0.0}],
  "seat_hint": {"centre_id": 1, "seat_no": 4, "kendall_tau": 0.0},
  "evidence": ["plain-English evidence lines"],
  "uncertainty_note": "This is evidence, not proof. ..."
}
```
`seat_hint` may be null.

### AttackResult
```json
{"attack_id": "full_collusion_before_T", "title": "", "blocked": true, "code": "TOO_EARLY",
 "reason": "", "check": "vault.release_service.build_bundle", "audit_seq": 0, "duration_ms": 0,
 "steps": ["what the attack tried"]}
```

## 10. Rules for every Claude Code session

1. Plan first: show the files, functions and tests you will write, then wait for approval.
2. Edit only your module's folder and its tests. Routers load automatically (section 9), so `main.py` needs no change.
   Tests run with temporary data and keystore folders set up in `tests/conftest.py`; reuse its `clean_audit` fixture.
3. Security randomness only from `secrets` / `core.crypto.rand_bytes`. Synthetic data and benchmarks may use `numpy.random.default_rng(seed)`.
4. Every security check raises `SecurityViolation` with a code from the list and is audited. Never return a hard-coded "blocked" message.
5. No hard-coded demo results anywhere. Every number shown comes from running code.
6. Never write secrets, shares, keys or OTPs to the DB or logs (the OTP may appear in API responses only in DEMO_MODE).
7. Tests in `backend/tests/test_<module>.py`. Every security check has a pass test and a fail test. Run `pytest -q` before saying you are done.
8. Python 3.12, type hints, Pydantic v2 schemas, functions under about 40 lines.
9. The full scale (500 centres, 3,000 questions) must run on a laptop CPU. State how long your step takes.
10. At the end, print a short summary: what was built, how to run it, test results, any contract change.

## 11. Commands (Windows)

- Backend: `cd backend`, `venv\Scripts\activate`, `uvicorn app.main:app --reload --port 8000`
- Time server: from `backend/`, `uvicorn timeserver.main:app --port 8001`
- Frontend: `cd frontend`, `npm run dev`
- Seed the whole demo: from `backend/`, `python -m scripts.demo_setup` (`--minutes 5 --yes --inprocess-time`); walk the story: `python -m scripts.demo_release [--auto]`
- Everything at once (Windows): `powershell -ExecutionPolicy Bypass -File backend/scripts/start_all.ps1`
- Tests: from `backend/`, `pytest -q`
