# Ghost Paper

**Team Port 443 · VertechX 14.0 · Problem statement: Ghost Paper**

Every centre gets its own equally fair paper, sealed so that it opens only when **three trustees, the centre's own device and the exam clock** all agree. Every question carries its setter's eSign, so a print station can prove the paper is genuine. If a paper leaks, the tracer names the likely paper, centre, seat or setter and says how sure it is, without ever declaring anyone guilty.

## Problem to solution

| Problem statement asks for | What we built | How we prove it |
|---|---|---|
| Distinct papers per centre, equal difficulty, equal topic split, limited setter exposure | 500 papers of 90 questions (9 per topic) from a 3,000-question bank of 40 setters; setter caps 6 / 10 / 14; any two papers share at most 12 questions; each question in at most 25 papers; Rasch fairness spread at most 0.5 | `test_papers.py`, `GET /api/papers/report`, Papers page |
| Know the papers come from genuine setters | Mock Aadhaar eSign: OTP, short-lived certificate from an eSign provider, signature over the exact question text; the print station re-verifies all 90 questions | `test_bank.py`, `GET /api/print/{c}/verify`, attacks `unsigned_question`, `tampered_question` |
| Role and time-based access, centre-specific papers | Each paper is encrypted under K_c = HKDF(S_c ‖ TK_c ‖ D_c): trustee shares, a time-locked key and the centre device secret | `test_vault.py`, attack `full_collusion_before_T` |
| 3-of-5 trustee authorisation, validated centre credentials, auditable release | Shamir 3-of-5 shares wrapped per centre; signed, nonce-protected, fresh approvals; challenge-response with the centre device key; hash-chained audit log | `test_vault.py`, attacks `forged_approval`, `replayed_approval`, `stale_approval` |
| Offline retrieval within 200 bytes | One signed 158-byte release bundle for online and offline centres (2 binary SMS segments or a small QR); the device rejects tampering, replays and misdirection | `test_offline.py`, attacks `sms_replay`, `sms_tamper`, `wrong_centre` |
| Integrity, verifiable assignments, tamper-evident logs | Signed manifests per sealed paper; salted, signed Merkle ledger of all assignments with root copies at every trustee; hash-chained audit log | `test_ledger.py`, attacks `ledger_tamper`, `ciphertext_swap` |
| Leak investigation: complete, partial, altered and mixed leaks with confidence and honest uncertainty | LeakLens: text and photo (OCR) tracing, per-centre numeric fingerprints, mixture and setter-memory hypotheses, seat order, an uncertainty note on every result | `test_trace.py`, 1,000-leak benchmark (`docs/benchmark_results_n1000.json`) |

## Architecture

- `backend/` - FastAPI on port 8000; nine module routers under `/api`: bank (eSign), papers, vault (trustees, release), offline (SMS), ledger, printing (QR), trace (LeakLens), benchmark, attacks.
- `backend/timeserver/` - a separate FastAPI app on port 8001, its own trust domain: it releases the exam's time key only at T.
- `frontend/` - React + Vite + Tailwind CSS console on port 5173 (13 pages) that talks to `/api`.
- SQLite (`backend/data/ghost.db`) holds public data only; simulated device secrets live in `backend/keystore/` (both git-ignored).
- Full contracts: [CLAUDE.md](CLAUDE.md). Build notes and results per module: [PROGRESS.md](PROGRESS.md). Judge pack: [docs/JUDGE_PACK.md](docs/JUDGE_PACK.md).

## The lock in five lines

1. A random S_c per centre is split into 5 Shamir shares (any 3 rebuild it); each share is wrapped with the centre device secret D_c.
2. A random TK_c per centre is encrypted to the time server's public key for T, so nobody can open it before T.
3. The paper key is K_c = HKDF(S_c ‖ TK_c ‖ D_c): people, time and place are all required.
4. At release, a signed 158-byte bundle carries 3 wrapped shares and the time key, the same for online and offline centres.
5. The centre device checks signature, target, counter and time key before it can decrypt its own paper.

## Trust assumptions

1. The time server is honest and never releases the key for T before T (upgrade path: drand tlock).
2. Provisioning is a trusted one-time step; plaintext keys exist only in memory there.
3. Trustees alone cannot open papers, even all five with every centre, because they lack the time key.
4. The time server alone cannot open papers: it lacks trustee shares, centre secrets and the sealed files.
5. The SMS gateway is untrusted: the bundle is signed and useless without the centre's device secret.
6. The centre device secret is escrowed with the exam authority for post-exam forensics only.

## Run it (Windows PowerShell)

Setup, once (Python 3.12 or 3.13, Node 20+):

```powershell
cd backend
py -3.12 -m venv venv    # or py -3.13
venv/Scripts/python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
venv/Scripts/python.exe -m pip install -r requirements.txt
cd ../frontend
npm install
```

Demo:

```powershell
powershell -ExecutionPolicy Bypass -File backend/scripts/start_all.ps1      # API 8000, time server 8001, frontend 5173
cd backend
venv/Scripts/python.exe -m scripts.demo_setup --minutes 5                    # fresh demo state, T in 5 minutes
venv/Scripts/python.exe -m scripts.demo_release                              # the story, step by step (or --auto)
```

Open http://localhost:5173. For phones (QR scanning needs HTTPS): `ngrok http 5173` and open the https link.
To start over: stop the API window, then `backend/scripts/reset_demo.ps1`. For a rehearsal without the time server window: add `--inprocess-time` to both scripts.

## Tests

```powershell
cd backend
venv/Scripts/python.exe -m pytest -m "not slow"     # fast suite
venv/Scripts/python.exe -m pytest                   # everything, including OCR, embeddings, full-scale and end-to-end
```

## Known limitations

- eSign and SMS are mocks of the real services (Aadhaar eSign ESP, an SMS gateway); the protocol around them is real.
- Provisioning is trusted, and the time server is assumed honest (see the trust assumptions and their upgrade paths).
- The question bank is synthetic (generated content, no real candidate data); simulated devices keep their secrets in files.
- Leak attribution is evidence, not proof: a leak can be retyped by someone other than the person who took it.

## Tools declared

Python, FastAPI, Uvicorn, SQLAlchemy, Pydantic, cryptography, PyCryptodome, NumPy, SciPy, pandas, scikit-learn, RapidFuzz,
sentence-transformers (all-MiniLM-L6-v2) with PyTorch (CPU), EasyOCR, OpenCV, Pillow, Faker, ReportLab, qrcode, httpx, pytest;
React, Vite, Tailwind CSS, React Router, Recharts, Leaflet / react-leaflet, html5-qrcode, axios, clsx.
**AI assistance:** Claude (Anthropic) was used to design and build this project.
