# Ghost Paper - judge pack (Team Port 443)

## 1. 60-second pitch

Exam papers leak because too many people can see them too early, and because every centre gets the same paper, nobody can tell where a leak came from. Ghost Paper fixes both. Every one of 500 centres gets its own paper, all equally fair, and each paper is sealed so it opens only when three things agree: three of five trustees approve, the centre's own device is present, and an independent time server releases its key at exam time. Even all five trustees together cannot open a paper one second early. The hundred offline centres unlock with the same signed 158-byte message by SMS. Every question carries its setter's eSign, so the print station proves the paper is genuine before printing, and every printed page has a signed QR code. If a paper still leaks, our tracer names the likely paper, centre, seat or setter, with a confidence level and an honest uncertainty note, and in a 1,000-leak benchmark it never accused an innocent centre.

## 2. Demo order (about 6 minutes)

| Time | What we show | Where |
|---|---|---|
| 0:00 | The map: 500 sealed centres, 100 offline, countdown to T | Dashboard |
| 0:40 | Two trustees approve: release refused (INSUFFICIENT_APPROVALS); the third approves: still refused before T (TOO_EARLY) | Trustees, `demo_release` steps 2-3 |
| 1:40 | T passes: centres fetch and open; offline centres open from a 158-byte SMS (byte meter, hex fields, QR fallback) | Centres, Offline SMS |
| 2:40 | Print station: manifest, ledger and eSign 90/90 ticks; per-seat PDFs; scan a page QR (GENUINE), edit it (TAMPERED) | Print, Scan |
| 3:40 | A leak from seat 4's copy, retyped with edits and decoys: traced to the centre and the seat, with the uncertainty note | Leak tracer |
| 4:40 | Judges press Run all: 13 real attacks blocked by named checks, the control release succeeds | Attack console |
| 5:30 | Benchmark numbers and the audit chain | Benchmark, Audit log |

## 3. Requirement traceability

| Requirement (problem statement) | Module | Proof (endpoint or test) | Status |
|---|---|---|---|
| Centralised question bank | M1 bank | `POST /api/bank/seed`, `test_bank.py::test_bank_counts` | Done |
| Distinct paper per centre | M2 papers | `test_papers.py::test_counts_and_topics` | Done |
| Comparable difficulty | M2 papers | `test_papers.py::test_fairness` (spread at most 0.5 at theta -1, 0, 1) | Done |
| Equal topic split (9 per topic) | M2 papers | `test_papers.py::test_counts_and_topics` | Done |
| Limit questions per setter (6 per paper) | M2 papers | `test_papers.py::test_setter_caps` | Done |
| Limit setter exposure | M2 papers | caps for pairs (10) and triples (14), exposure at most 25 | Done |
| Role-based access | M3, M6 | trustee and centre device keys; investigator token on the tracer | Done |
| Centre-specific assignment | M3, M4 | per-centre keys; `test_vault.py::test_bundle_checks` (WRONG_TARGET) | Done |
| Time-window access | M3 | time server; `test_timeserver.py::test_key_before_T` | Done |
| 5 trustees, at least 3 approvals | M3 | `test_vault.py::test_two_approvals_after_T`, `test_any_three_trustees` | Done |
| Validate centre credentials | M3 | challenge-response; `test_vault.py::test_challenge` | Done |
| Auditable authorisation and release | M0, M3 | hash-chained audit log; `GET /api/audit/verify` | Done |
| Offline retrieval, payload at most 200 bytes | M4 | 158-byte bundle; `test_offline.py` | Done |
| Secure sync without bypassing release rules | M4 | same bundle and checks as online; REPLAY on re-delivery | Done |
| Hashes of papers and assignments | M3, M4 | manifests; Merkle ledger; `test_ledger.py` | Done |
| Detect retrospective manipulation | M4, M1 | LEDGER_MISMATCH, BAD_SIGNATURE on edited questions | Done |
| Leak investigation: complete, partial, altered, mixed | M6 | `test_trace.py`; 1,000-leak benchmark | Done |
| Confidence and evidence, never automatic guilt | M6 | TraceResult with evidence lines and an uncertainty note | Done |
| 500 centres, 100 offline, 3,000 questions, 10 topics, 40 setters x 75, 90 per paper | all | `core/config.py`; tests above | Done |

## 4. Threats and defences

| Threat | Defence | Check that stops it | Attack in console |
|---|---|---|---|
| All trustees and a centre collude before T | Time-locked TK_c | time server refuses sk_T (TOO_EARLY) | `full_collusion_before_T` |
| Two trustees act alone | 3-of-5 Shamir | INSUFFICIENT_APPROVALS | `two_trustees_only` |
| Forged trustee approval | Ed25519 signatures | BAD_SIGNATURE | `forged_approval` |
| Replayed approval | Single-use nonces | NONCE_REUSED | `replayed_approval` |
| Old approval reused | Freshness window | STALE_APPROVAL | `stale_approval` |
| SMS replayed | Strictly increasing counter | REPLAY | `sms_replay` |
| SMS tampered | Release-service signature | BAD_SIGNATURE | `sms_tamper` |
| Bundle sent to the wrong centre | Exam and centre inside the signed bundle | WRONG_TARGET | `wrong_centre` |
| Assignment changed in the database | Signed Merkle root, trustee copies | LEDGER_MISMATCH | `ledger_tamper` |
| Question without eSign | eSign required | UNSIGNED_CONTENT | `unsigned_question` |
| Signed question edited later | Signature over the content hash | BAD_SIGNATURE | `tampered_question` |
| Sealed papers swapped | Signed manifest | MANIFEST_MISMATCH | `ciphertext_swap` |
| Fake or moved page QR | Centre device signature per page | TAMPERED | `fake_qr` |
| Insider reads the database | Only ciphertext, public keys and signatures are stored | no plaintext papers, shares or keys at rest (`test_vault.py::test_nothing_secret_at_rest`) | - |
| Insider frames a centre with a leak | Decoy-resistant attribution, uncertainty note | MIX_MIN_SHARE rule; framing test | - |
| Setter leaks from memory | Setter defaults are never printed | SETTER_MEMORY verdict | - |

## 5. Trust assumptions and upgrade paths

| Assumption | Upgrade path |
|---|---|
| The time server is honest and keeps sk_T secret until T | drand tlock (a decentralised threshold beacon) |
| Provisioning is a trusted one-time step | Run it in an HSM or an attested enclave |
| Simulated device secrets in files | HSMs or secure elements in centre devices and trustee tokens |
| Mock eSign provider | A licensed Aadhaar eSign ESP |
| Mock SMS gateway | A real SMS gateway (the bundle is already 2 binary segments) |

## 6. Benchmark (inserted by `scripts/judge_pack.py` from the results file)

<!-- BENCHMARK:START -->
| Metric | Result |
|---|---|
| Single-source leaks: right paper first | 100.0% |
| Right paper in the top 3 | 100.0% |
| Mixed leaks: all sources found | 78.4% |
| Setter-memory leaks: right setter | 100.0% |
| Fabricated leaks recognised | 100.0% |
| **False accusations** (confident and wrong centre) | **0.0%** (0 of 1000) |
| Framing resistance (decoy paper never on top) | 91.2% |
| Trace time | 53.79 s for 1000 leaks (mean 0.0538 s) |

n = 1000, seed 7, embeddings True, threshold 0.81, recorded 2026-12-10T17:20:28Z at commit 3d3b645.
<!-- BENCHMARK:END -->

## 7. Likely questions

1. **What if the time server is compromised?** It alone cannot open a paper: it has no trustee shares, centre secrets or sealed files. It could release the key early, which is why the upgrade path is drand tlock, a threshold beacon with no single holder.
2. **What if 3 trustees collude?** Before T they still need the time key, so they get TOO_EARLY. After T, 3 trustees plus the centre device is exactly the legitimate release.
3. **How do you know the papers are fair?** Each question has a Rasch difficulty; for abilities -1, 0 and 1 the expected scores of all 500 papers differ by at most 0.5 marks out of 90. The Papers page plots 20 papers' curves.
4. **Why not blockchain?** A signed Merkle root held by 5 independent trustees gives the same tamper evidence with no network, fees or delay, and it works offline.
5. **What if the leak is retyped?** Matching uses character n-grams, fuzzy matching and sentence embeddings, so typos and up to 10% edits still match; template numbers point to one centre even when retyped.
6. **Can someone frame a centre with decoys?** A second paper must explain at least 25% of the matched items on its own before it counts, so 20% decoys from another paper cannot pass as a second source; the note names the possible framing paper.
7. **How big is the SMS?** 158 bytes: version, exam, centre, counter, three 17-byte wrapped shares, a 32-byte time key and a 64-byte signature. Two binary SMS segments or a small QR code.
8. **Where is Aadhaar used and what do you store?** Only the mock eSign flow. We never store an Aadhaar number: setters have a random token, and only its last 4 characters are shown.
9. **What if a centre's device is stolen?** Before T it cannot open the paper without 3 trustees and the time key. After T it holds only its own paper.
10. **What if the database is edited?** Signed manifests, the signed and trustee-held ledger root, setter eSigns and the hash-chained audit log all detect it; the attack console shows each.
11. **How accurate is the tracer?** See the benchmark above: measured on 1,000 synthetic leaks following the problem statement's rules, with false accusations reported first.
12. **Does the tracer decide who is guilty?** No. Every result starts "This is evidence, not proof." and names the strongest alternative and the main limitation.
