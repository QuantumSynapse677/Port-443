"""The Ghost Paper fixed conditions and our design numbers. Change them here and nowhere else."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"           # generated files, git-ignored
PACKAGES = DATA / "packages"   # <centre>-<variant>.glk
KEYS = DATA / "keys"           # centre private keys and trustee shares: never commit

IST = timezone(timedelta(hours=5, minutes=30))
EPOCH = datetime(2026, 1, 1, tzinfo=IST)  # release-code times are minutes since this

EXAM_ID = "GP26S1"

# Fixed conditions from the brief
N_CENTRES = 500
OFFLINE_FRACTION = 0.20        # share of centres offline at release time
N_TOPICS = 10
N_SETTERS = 40
ITEMS_PER_SETTER = 75
ITEMS_PER_PAPER = 90
PER_TOPIC = 9
SETTER_CAP = 6                 # the brief's limit per setter per paper
N_TRUSTEES = 5
THRESHOLD = 3                  # approvals needed, plus valid centre credentials
MAX_OFFLINE_PAYLOAD = 200      # bytes

# Our design choices (blueprint section 2)
SETTERS_PER_TOPIC = N_SETTERS // N_TOPICS               # assumption: 4 setters per topic
ITEMS_PER_TOPIC = SETTERS_PER_TOPIC * ITEMS_PER_SETTER  # 300
SETTER_TARGET = 3              # what we enforce: 9 items from 4 setters can't do better than 3
VARIANTS = 2                   # 0 = primary, 1 = backup sharing no items with the primary
EXPOSURE_CAP = 20              # most papers any item may appear in, per variant set
OVERLAP_CAP = 10               # most items two primary papers may share
TCC_THETAS = (-1.0, 0.0, 1.0)  # abilities where every paper's expected score must match
TCC_TOLERANCE = 0.5            # marks
RELEASE_WINDOW_MIN = 10        # trustee apps refuse approvals before release time minus this

assert N_SETTERS * ITEMS_PER_SETTER == N_TOPICS * ITEMS_PER_TOPIC == 3000
assert PER_TOPIC * N_TOPICS == ITEMS_PER_PAPER
assert SETTER_TARGET <= SETTER_CAP
