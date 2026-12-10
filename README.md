# Ghost Paper

**Team Port 443 · VertechX 14.0 24-hour hackathon · Problem statement: Ghost Paper**

Every exam centre gets its own equally fair paper. Each paper stays locked until exam time, even if every trustee colludes, and offline centres unlock with a 158-byte signed SMS. Every question carries the setter's eSign, so a print station can prove where it came from. If a paper leaks, the tracer names the likely centre, seat or setter, and says how confident it is.

The full spec, numbers and contracts are in [CLAUDE.md](CLAUDE.md). Read it before writing code.

## Status

| Module | What | Owner | Status |
|---|---|---|---|
| M0 | Core foundation: config, crypto, Merkle, keystore, audit log, DB, API shell | Person A | Done |
| M1 | Question bank + setter eSign | Person B | To do |
| M2 | Paper generation, fairness, numerical fingerprints | Person B | To do |
| M3 | Vault, trustees, time lock, time server | Person A | To do |
| M4 | Offline SMS release + assignment ledger | Person A | To do |
| M5 | Print station, seat copies, QR | Person B | To do |
| M6 | Leak tracer + OCR | Person C | To do |
| M7 | Accuracy benchmark | Person C | To do |
| M8 | Attack console | Person D | To do |
| M9 | React frontend | Person D | To do |
| M10 | Integration + demo | Everyone | To do |

## Setup (Windows PowerShell)

```powershell
cd backend
py -3.12 -m venv venv
venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

## Run

```powershell
# from backend/, with the venv active
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs for the API, and http://localhost:8000/api/health to see which modules are loaded.

## Tests

```powershell
# from backend/
pytest
```

## How we work

- One branch per module (`feat/m1-bank`, `feat/m3-vault`, ...). Merge into `main` only when that module's tests pass.
- One Claude Code session per module: `/clear`, paste the module prompt, review the plan, then approve.
- Shared interfaces live in `CLAUDE.md`. Change them only in the same commit, and tell the team.

## Security notes

- `backend/data/` and `backend/keystore/` are git-ignored. They hold sealed papers, centre secrets and trustee shares. Never commit them or paste them anywhere.
- All demo data is synthetic. No real candidate or Aadhaar data.

## Tools declared

Python, FastAPI, SQLAlchemy, cryptography, PyCryptodome, OR-Tools, scikit-learn, RapidFuzz, sentence-transformers, EasyOCR, ReportLab, qrcode, React, Vite, Tailwind CSS. AI assistance: Claude (Anthropic) helped design the system, write `CLAUDE.md`, and build M0.
