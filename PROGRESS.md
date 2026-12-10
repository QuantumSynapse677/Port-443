# Progress

## Working rules (every module)

1. Start from an up-to-date `main` and create a branch `feat/m<number>-<name>`, for example `feat/m1-bank`.
2. Show the plan first (files, functions, tests) and wait for approval before writing code.
3. Build only that module, in its own folder plus its tests. Never rewrite another module's files. If a shared
   interface in `CLAUDE.md` must change, say so first, then update `CLAUDE.md` in the same commit.
4. Run the module's tests and the full suite (`venv\Scripts\python.exe -m pytest` from `backend/`) before calling
   it done. Never weaken or delete a test to make it pass; fix the code.
5. When all tests pass: commit with a clear message, merge into `main`, push, and delete the feature branch.
6. End each module with a short summary: what was built, test results, how long the full-scale run takes,
   and any change to `CLAUDE.md`.
7. Keep secrets (`keystore/`, `data/`) out of git, never print keys, shares or OTPs, and never hard-code results.
8. If something fails twice, stop and explain the problem instead of trying random fixes.

Build order: M1, M2, M3, M4, M6, M5, M8, M9, M7, M10. Feature work stops 6 hours before the deadline;
after that, only fixes and demo prep.

## Status

| Module | What | Owner | Status |
|---|---|---|---|
| M0 | Core foundation: config, crypto, Merkle, keystore, audit log, DB, API shell | Person A | Done |
| M1 | Question bank + setter eSign | Person B | Done |
| M2 | Paper generation, fairness, numerical fingerprints | Person B | Done |
| M3 | Vault, trustees, time lock, time server | Person A | Done |
| M4 | Offline SMS release + assignment ledger | Person A | Done |
| M5 | Print station, seat copies, QR | Person B | Done |
| M6 | Leak tracer + OCR | Person C | Done |
| M7 | Accuracy benchmark | Person C | Done |
| M8 | Attack console | Person D | Done |
| M9 | React frontend | Person D | Done |
| M10 | Integration + demo | Everyone | Done |

## Notes

### M0 core
- 22 tests in `backend/tests/test_core.py`. `GET /api/health` lists the module routers that loaded.
- Environment on the team laptop: Python 3.13 in `backend/venv` (3.12 is not installed); write code that also runs on 3.12.

### M1 question bank and setter eSign
- Seed: `POST /api/bank/seed {"seed": 7}`; in other modules' tests call `bank.service.ensure_seeded(7)` once.
- Full scale on the team laptop: generating 3,000 questions takes about 2.4 s (6 de-duplication rounds,
  max TF-IDF cosine 0.8485); seeding plus eSigning every question takes about 3.5 s.
- Tests: 20 in `backend/tests/test_bank.py`; full suite 42 passed.
- Content: 10 topics x 20 concepts x 4-6 facts in `topics.py`. Each fact is written to be false for every concept
  outside its family, because other concepts' facts become wrong options. 30 numeric template kinds in `templates.py`,
  each with at least 31 value combinations, clean answers and computed wrong answers.
- Security: OTPs exist only as hashes in memory; each eSign session uses a fresh key that is never saved;
  the only stored private key is the mock ESP issuer key (`keystore/system/esp.json`).
- Gotcha fixed: SQLite stores -0.0 as 0, which changed the signed content hash; difficulties are normalised to 0.0.
- For M2: take questions from `load_bank()`, and provide `papers.service.variant_values(centre_id, qid)` returning
  values chosen from `template["params"]` (empty dict for non-templates). `render_question` picks it up automatically.
- For M5: verify a paper's questions with `verify_question_signature(q, cert_cache)` on `load_bank()` dicts.

### M2 papers and numerical fingerprints
- Generate: `POST /api/papers/generate {}`; in other modules' tests call `bank.service.ensure_seeded(7)` then
  `papers.service.ensure_generated(bytes(32))` (never a random seed in tests).
- Full scale on the team laptop: 500 papers in about 1.1 s of assembly, 2.2 s end to end through the API
  (verify 3,000 signatures, assemble, assign, variants, encrypt the index, report). 0 restarts.
- Result with a random seed: max overlap 12, mean 2.5; setter caps 6/10/14 reached but never exceeded; exposure 12-25;
  fairness spread at most 0.40 (limit 0.5); every paper within target +/- 0.2.
- Tests: 12 in `backend/tests/test_papers.py` (1 marked slow); full suite 54 passed.
- The forensic index (`data/forensic_index.bin`) is the only place paper compositions, the assignment and the variants are
  stored; read it only through `forensic_index()`. Keys: keystore system/forensic, system/variants, system/paper_seed.
- For M3: seal `build_paper_json(centre_id)`; once sealed_papers has rows, `generate_all` refuses (409) unless force in DEMO_MODE.
- For M4/M6: the assignment is in `forensic_index()["assignment"]`; template numbers per centre in `["variants"]`.
- Added `bank.service.reload_bank()` (M1 interface addition) and moved the bank generator's sklearn/faker imports inside functions.

### M3 vault, trustees and time lock
- A paper opens only when 3 of 5 trustees approve (people), the centre device's D_c is present (place) and the time
  server has released sk_T (time). Even all 5 trustees plus every centre get TOO_EARLY before T (tested).
- Full scale on the team laptop: provisioning all 500 centres takes 14-19 s (limit 60 s).
- Tests: 6 in `test_timeserver.py`, 15 in `test_vault.py` (1 slow); full suite 75 passed in 73 s.
- In other modules' tests: `bank.service.ensure_seeded(7)`, `papers.service.ensure_generated(bytes(32))`, then
  `vault.service.ensure_provisioned()`, or provision a throwaway exam id with `centre_ids=[...]` so the main exam is untouched.
- Deviations: counters for non-main exams live in keystore system/counters_<exam_id> (release_counters has no exam column);
  build_bundle returns 409 for an unknown exam or a centre outside it. Challenges and OTPs are in memory, so a restart drops them.
- Manual demo (two terminals, from backend/):
  1. `venv/Scripts/python.exe -m uvicorn timeserver.main:app --port 8001`
  2. `venv/Scripts/python.exe -m uvicorn app.main:app --port 8000`
  3. `curl -X POST localhost:8000/api/bank/seed -H "Content-Type: application/json" -d "{\"seed\":7}"`
  4. `curl -X POST localhost:8000/api/papers/generate -H "Content-Type: application/json" -d "{}"`
  5. `curl -X POST localhost:8000/api/vault/provision -H "Content-Type: application/json" -d "{\"minutes_from_now\":2}"`
  6. `curl -X POST localhost:8000/api/trustees/1/approve` (then 2 and 3)
  7. Before T: `curl -X POST localhost:8000/api/centres/1/release-and-open` -> 403 TOO_EARLY. After T: the paper (90 questions).

### M4 offline release and assignment ledger
- Offline centres get the same 158-byte signed bundle (2 binary SMS segments, under the 200-byte limit) through a mock,
  untrusted gateway and open it with exactly the online checks. Tampered, replayed, misdirected and oversized messages are refused.
- Full scale: dispatching to the 100 offline centres takes about 2.6 s; committing the 500-leaf ledger is under a second.
- The ledger root is signed and copied into all 5 trustee keystores, so a replaced root is caught even when re-signed with the real key.
- Tests: 7 in `test_offline.py` (1 slow), 7 in `test_ledger.py`; full suite 89 passed in 101 s.
- In other modules' tests: `ledger.service.ensure_committed()` after `papers.service.ensure_generated(bytes(32))`. M5 calls
  `ledger.service.verify_centre(c)` before printing.
- `ledger.commit()` creates the centres if needed (its leaves reference the centres table).

### M6 leak tracer (LeakLens)
- Accuracy in the tests: 199/200 edited bank questions matched to the right question, 0/100 invented questions accepted;
  clean single leaks, single leaks with 10% edits and 20% decoys, 2- and 3-paper mixes, setter memory and fabricated leaks
  all attributed correctly; numeric fingerprints separate two papers that share the same questions; a framing attempt
  (20% real decoys from one other paper) still points only at the true paper.
- Speed: 90-item trace 0.07 s with embeddings off, 0.82 s with embeddings on; OCR of a 1600 x 2420 px page about 53 s on CPU.
- Calibration (embeddings on, n 400, seed 3): threshold 0.81, precision 0.985, recall 0.98, F1 0.982 (data/trace_calibration.json).
- Tests: 15 in `test_trace.py` (2 slow, seat hint skipped until M5); full suite 103 passed, 1 skipped, in 3 minutes.
- Deviation: MIX_MIN_SHARE 0.25. With the prompt's formula alone, 20% decoys from one other paper beat the true single paper by
  about 16 log-points (worked out on paper), so a mixture must have every paper explain 25% of the matched items on its own.
- Every endpoint needs X-Investigator-Token (default demo-investigator). Seat hints switch on automatically once M5 exists.

### M7 accuracy benchmark
- Full run (n 1000, seed 7, embeddings on, threshold 0.81, git e3679bf): single top-1 100.0%, single top-3 100.0%,
  mixed exact 78.4%, mixed recall 78.4%, setter accuracy 100.0%, fabricated precision 100.0% and recall 100.0%,
  false accusation rate 0.0% (0 of 1,000), framing resistance 91.2%; trace time 53.8 s in total (mean 0.054 s, p95 0.075 s).
- Weak spot: mixed leaks where one source gives only a few items (the leak rules allow as few as 5); MIX_MIN_SHARE 0.25
  then treats that source as decoys. That is the trade-off that keeps false accusations at zero under framing.
- The tracer now scales hypothesis confidences by the chance the leak is real when the verdict is FABRICATED.
- Tests: 4 in `test_benchmark.py`. Run: `python -m app.modules.benchmark.service --n 1000 --seed 7` or POST /api/benchmark/run.

### M5 print station, seat copies and QR
- Before printing, the station proves three things: the sealed paper is the system's (manifest), it is the paper committed to
  this centre (ledger), and all 90 questions carry a valid setter eSign and match the signed text exactly.
- 30 per-seat PDFs (9 pages each, a signed QR per page) render in about 9.5 s; a sample is saved at data/sample_001-004.pdf.
- Scanner statuses: GENUINE, TAMPERED (bad signature), UNKNOWN (copy never issued), DUPLICATE (page seen at another seat).
- Seat hints in the tracer now work: a leak in seat 7's printed order is traced to centre 1, seat 7 (test_trace_seat.py).
  The tracer's seat analysis reports "not available" instead of failing when the exam is not sealed or the time server is down.
- `tests/world.py` has `open_main_exam(provision_ids, open_ids, T=None)` for M8 and M10.
- Tests: 10 in `test_printing.py`, 1 in `test_trace_seat.py`.

### M8 attack console
- run_all on the test world: 13/13 attacks blocked by their named checks, control (legit_release) succeeds, 17.1 s with 4 workers:
  full_collusion_before_T TOO_EARLY, two_trustees_only INSUFFICIENT_APPROVALS, forged_approval BAD_SIGNATURE,
  replayed_approval NONCE_REUSED, stale_approval STALE_APPROVAL, sms_replay REPLAY, sms_tamper BAD_SIGNATURE,
  wrong_centre WRONG_TARGET, ledger_tamper LEDGER_MISMATCH, unsigned_question UNSIGNED_CONTENT,
  tampered_question BAD_SIGNATURE, ciphertext_swap MANIFEST_MISMATCH, fake_qr BAD_SIGNATURE.
- Every attack runs in a subprocess on a sandbox copy (SQLite backup API; the keystore is hard-linked, which is safe because
  keystore.save always writes a new file and os.replace()s it). The test proves the live ledger root, counters, sealed papers,
  approvals, keystore file hashes and audit chain are unchanged after run_all.
- `core.schemas.AttackResult` gained `steps: list[str]`.
- Test hygiene fix in M0's `test_core.py`: the keystore round-trip test wrote over centre 12's real device keystore; it now
  restores the original in a finally block (it only showed once test_attacks, which sorts first, created the centres).
- Tests: 17 in `test_attacks.py`; full suite 136 passed (slow included) in 4.4 minutes.

### M9 frontend
- React 19 + Vite + Tailwind CSS v4, Recharts, Leaflet (with a plain SVG map when tiles cannot load), html5-qrcode. No web fonts or CDNs.
- Run: backend on 8000 and time server on 8001 (see M3 notes), then `npm --prefix frontend install` once and
  `npm --prefix frontend run dev`; open http://localhost:5173. `npm --prefix frontend run build` passes.
- Phones (camera scanning needs HTTPS): run `ngrok http 5173` and open the https link; vite.config.js allows any host.
- 13 pages: Dashboard, Setter eSign, Papers, Trustees, Centres, Offline SMS, Ledger, Print, Scan, Leak tracer, Benchmark,
  Attack console, Audit log. Checked against the live API at 1366 x 768: every page renders, no console errors; the attack
  console ran 13/13 blocked with the control passing in 14.7 s; the tracer attributed a mixed sample to both true papers.
- Deviation: no mock-data mode. Mocks were only for building before the backend existed; it was complete, so the pages
  call the real API directly. A blocked 403 resolves to {blocked, code, reason, detail} and renders as a BlockedCard.
- The first trace after the API starts loads the embedding model (up to a minute); set GHOST_TRACE_WARMUP or trace once before the demo.

### M10 integration, demo scripts and judge pack
- `python -m scripts.demo_setup [--minutes 5] [--yes] [--inprocess-time]` (from backend/): resets data/ and keystore/, seeds,
  generates with a fresh secret seed, commits the ledger, seals all 500 papers, warms and calibrates the tracer. 62 s.
- `python -m scripts.demo_release [--auto] [--inprocess-time]`: the 9-step story. Rehearsal (T 2 minutes out, in-process time
  server): INSUFFICIENT_APPROVALS, TOO_EARLY, countdown, 400 online + 100 offline (158-byte SMS) opened, print 90/90 eSign,
  30 copies, QR GENUINE, leak traced to centre 1 seat 4, 13/13 attacks blocked with the control passing, audit chain valid;
  138 s including about 60 s of countdown.
- `backend/scripts/start_all.ps1` opens API (with tracer warm-up), time server and frontend; `reset_demo.ps1` rebuilds the state.
- `python -m scripts.judge_pack` inserts the benchmark numbers into docs/JUDGE_PACK.md; the full 1,000-leak record is kept in
  docs/benchmark_results_n1000.json (data/ is wiped by demo_setup, so run the benchmark again from the UI if you want fresh numbers).
- Tests: `test_contracts.py` (every CLAUDE.md endpoint exists; all 9 modules load), `test_e2e.py` (slow: the story in-process).
- Small fixes in other modules: trace router warm-up with GHOST_TRACE_WARMUP=1 (asked for in M6); the tracer's uncertainty
  note says "below 1%" instead of "0%" and names the framing paper from unexplained items only (it used all matched items).

## Known issues
- Mixed leaks: 78.4% recall in the benchmark. A source that contributes under 25% of the matched items is treated as decoys
  (MIX_MIN_SHARE); this is the price of zero false accusations under framing (trace/settings.py).
- OTP transactions and centre challenges live in memory, so an API restart drops pending ones (they are short-lived anyway).
- The first trace after the API starts loads the embedding model (up to a minute) unless GHOST_TRACE_WARMUP=1 (start_all sets it).
- demo_release prints its progress bar with carriage returns; piped into a file it shows one line per centre.
- Not done: the optional fresh-clone rehearsal.
