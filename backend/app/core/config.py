"""Fixed numbers from the problem statement, our own design limits, and paths.

The problem-statement numbers must never change. Design limits may be tuned,
but tell the team and update CLAUDE.md section 2 if you do.
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Fixed conditions (problem statement): never change these.
# ---------------------------------------------------------------------------
EXAM_ID = "VTX14-EXAM-01"

N_CENTRES = 500
OFFLINE_FRACTION = 0.20
N_OFFLINE_CENTRES = round(N_CENTRES * OFFLINE_FRACTION)  # 100

N_QUESTIONS = 3000
N_TOPICS = 10
QUESTIONS_PER_TOPIC = N_QUESTIONS // N_TOPICS  # 300
N_SETTERS = 40
ITEMS_PER_SETTER = 75

PAPER_SIZE = 90
PER_TOPIC = 9
MAX_PER_SETTER_IN_PAPER = 6

FAIRNESS_THETAS = (-1.0, 0.0, 1.0)
MAX_SCORE_SPREAD = 0.5

N_TRUSTEES = 5
TRUSTEE_THRESHOLD = 3

MAX_OFFLINE_PAYLOAD_BYTES = 200

LEAK_MIN_Q = 20
LEAK_MAX_Q = 90
LEAK_MAX_SOURCES = 3
LEAK_MAX_EDIT_FRACTION = 0.10
LEAK_MAX_DECOY_FRACTION = 0.20

# ---------------------------------------------------------------------------
# Our design limits (tunable).
# ---------------------------------------------------------------------------
MAX_PAIR_SETTER_IN_PAPER = 10
MAX_TRIPLE_SETTER_IN_PAPER = 14
MAX_PAPER_OVERLAP = 12
MAX_QUESTION_EXPOSURE = 25
NUMERIC_TEMPLATE_FRACTION = 0.20
APPROVAL_MAX_AGE_SECONDS = 3600
OTP_TTL_SECONDS = 300
CERT_TTL_SECONDS = 900

# ---------------------------------------------------------------------------
# Runtime settings and paths. Environment variables let tests use temp folders.
# ---------------------------------------------------------------------------
DEMO_MODE = os.getenv("DEMO_MODE", "true").strip().lower() in {"1", "true", "yes", "on"}

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("GHOST_DATA_DIR", BACKEND_DIR / "data"))
KEYSTORE_DIR = Path(os.getenv("GHOST_KEYSTORE_DIR", BACKEND_DIR / "keystore"))
DB_URL = os.getenv("GHOST_DB_URL", f"sqlite:///{(DATA_DIR / 'ghost.db').as_posix()}")

TIMESERVER_URL = os.getenv("GHOST_TIMESERVER_URL", "http://localhost:8001")
FRONTEND_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

# Roles allowed in the simulated device keystore (CLAUDE.md section 4).
KEYSTORE_ROLES = ("setter", "trustee", "centre", "system", "timeserver", "printer")

# Module routers that main.py tries to load. Order only affects Swagger grouping.
MODULE_NAMES = (
    "bank", "papers", "vault", "offline", "ledger",
    "printing", "trace", "benchmark", "attacks",
)
