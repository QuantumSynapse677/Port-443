# GhostLock

**Team Port 443 · VertechX 14.0 24-hour hackathon · Problem statement: Ghost Paper**
*Secure, resilient and traceable examination ecosystem for fair assessment, controlled information disclosure and intelligent leak attribution.*

Every exam centre gets its own paper: different questions, same difficulty. The paper stays encrypted until three things agree:

- **People:** at least 3 of the 5 trustees approve.
- **Place:** the centre's own key, unlocked by two officials.
- **Time:** the release time has been reached.

Centres that are offline at release time open their paper with a 112-byte release code. It fits in one SMS or a small QR code (the limit is 200 bytes). Every assignment is committed to a tamper-evident ledger before the exam. If anything leaks, **LeakLens** traces it to a centre, a booklet or the setter who wrote the questions, and says how confident it is.

Full design: [docs/BLUEPRINT.md](docs/BLUEPRINT.md). Shared file formats: [docs/schemas.md](docs/schemas.md).

## Team

| Role | Owns | Member |
|---|---|---|
| P1 | `forge/`: question bank, paper generation, fairness metrics, booklet fingerprints | |
| P2 | `vault/`: encryption, 3-of-5 release, centre keys, offline code; Trustee and Centre pages | |
| P3 | `leaklens/`: leak attribution, simulator; Leak Lab page | |
| P4 (lead) | `ledger/`, the `app/` shell, integration, slides | |

## Setup (Windows PowerShell)

Use Python 3.13 so everyone runs the same version (brand-new Python releases sometimes lack prebuilt wheels for libraries like these).

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then either activate the environment with `.\.venv\Scripts\Activate.ps1`, or use `.\.venv\Scripts\python.exe` wherever the commands below say `python`. Run everything from the repo root.

## Run

```powershell
python -m streamlit run app/Home.py
```

Golden path, from question bank to leak report. Each step works once its module is implemented:

```powershell
python -m forge.bank --source medmcqa
python -m forge.assemble --centres 500 --variants 2
python -m ledger.commit
python -m vault.package
python -m vault.release --trustees 1,3,4 --centre 237 --offline
python -m vault.centre --package data/packages/237-0.glk --code <code from the previous step>
python -m leaklens.attribute --leak samples/telegram_leak.txt
python -m leaklens.simulate --n 1000
python -m ledger.verify
```

## Tests

```powershell
python -m pytest
```

Each test file is its module's contract. Tests fail until that module is implemented, so make yours pass.

## Layout

| Folder | Contents |
|---|---|
| `common/` | `config.py` (fixed conditions and design numbers), `schemas.py` (shared data shapes) |
| `forge/` | `bank.py`, `assemble.py`, `metrics.py`, `fingerprint.py` |
| `vault/` | `shamir.py`, `keys.py`, `package.py`, `payload.py`, `release.py`, `centre.py` |
| `ledger/` | `merkle.py`, `log.py`, `commit.py`, `verify.py`, `anchor.py` |
| `leaklens/` | `extract.py`, `match.py`, `attribute.py`, `simulate.py`, `report.py` |
| `app/` | Streamlit: `Home.py` and the HQ, Trustee, Centre, Leak Lab and Verify pages |
| `tests/` | one contract test file per module |
| `docs/` | `BLUEPRINT.md`, `schemas.md` |
| `data/` | generated files, git-ignored |
| `samples/` | demo leak texts (add them as you go) |

## Security notes

- `data/` is git-ignored because it holds generated papers, centre private keys and trustee shares. Never commit it or paste it anywhere.
- All demo data is synthetic or from a public dataset. No real candidate data.

## Tools declared (brochure rule 4)

- Python 3.13 and the libraries in `requirements.txt`, including Streamlit, numpy, pandas, scikit-learn, rapidfuzz, cryptography, pycryptodome, argon2-cffi, plotly, qrcode, OpenCV, fpdf2 and Hugging Face `datasets`.
- Dataset: MedMCQA (`openlifescienceai/medmcqa` on Hugging Face), or a synthetic bank.
- AI assistance: Claude (Anthropic) helped research the problem, write `docs/BLUEPRINT.md`, and set up this repository skeleton (layout, shared formats, stubs and contract tests). Add anything else you use AI for here.
