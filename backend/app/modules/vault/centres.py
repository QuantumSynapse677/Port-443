"""Creates the 500 centres (100 offline) with their devices, the 5 trustees and the system key pairs."""

import secrets
import threading

import numpy as np
from sqlalchemy import func, select

from app.core import config, crypto, keystore
from app.core.db import SessionLocal, init_db
from app.core.models import Centre, Trustee
from app.modules.vault.centre_device import CentreDevice

CITIES = [
    ("Bengaluru", 12.9716, 77.5946), ("Mysuru", 12.2958, 76.6394), ("Chennai", 13.0827, 80.2707),
    ("Hyderabad", 17.3850, 78.4867), ("Mumbai", 19.0760, 72.8777), ("Pune", 18.5204, 73.8567),
    ("Delhi", 28.7041, 77.1025), ("Kolkata", 22.5726, 88.3639), ("Ahmedabad", 23.0225, 72.5714),
    ("Jaipur", 26.9124, 75.7873), ("Lucknow", 26.8467, 80.9462), ("Patna", 25.5941, 85.1376),
    ("Bhopal", 23.2599, 77.4126), ("Bhubaneswar", 20.2961, 85.8245), ("Guwahati", 26.1445, 91.7362),
    ("Kochi", 9.9312, 76.2673), ("Thiruvananthapuram", 8.5241, 76.9366), ("Coimbatore", 11.0168, 76.9558),
    ("Madurai", 9.9252, 78.1198), ("Visakhapatnam", 17.6868, 83.2185), ("Vijayawada", 16.5062, 80.6480),
    ("Nagpur", 21.1458, 79.0882), ("Indore", 22.7196, 75.8577), ("Surat", 21.1702, 72.8311),
    ("Chandigarh", 30.7333, 76.7794), ("Dehradun", 30.3165, 78.0322), ("Ranchi", 23.3441, 85.3096),
    ("Raipur", 21.2514, 81.6296), ("Srinagar", 34.0837, 74.7973), ("Shillong", 25.5788, 91.8933),
]
TRUSTEES = ["Controller of Examinations", "Registrar", "Chief Superintendent", "External Examiner", "Vigilance Officer"]
_lock = threading.Lock()


def system_keypair(name: str) -> dict:
    """{priv, pub} in keystore system/<name>, created once."""
    with _lock:
        if not keystore.exists("system", name):
            priv, pub = crypto.new_ed25519()
            keystore.save("system", name, {"priv": priv, "pub": pub})
    return keystore.load("system", name)


def ensure_centres() -> None:
    init_db()
    with _lock, SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Centre)):
            return
        rng = np.random.default_rng(11)
        offline = set(secrets.SystemRandom().sample(range(1, config.N_CENTRES + 1), config.N_OFFLINE_CENTRES))
        release = keystore.load("system", "release")["pub"] if keystore.exists("system", "release") else None
        for c in range(1, config.N_CENTRES + 1):
            city, lat, lon = CITIES[(c - 1) % len(CITIES)]
            db.add(Centre(id=c, name=f"GP Centre {c:03d} - {city}", lat=round(lat + rng.uniform(-0.15, 0.15), 4),
                          lon=round(lon + rng.uniform(-0.15, 0.15), 4), online=c not in offline,
                          device_pub=CentreDevice.create(c, release), status="sealed"))
        db.commit()


def ensure_trustees() -> None:
    init_db()
    with _lock, SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Trustee)):
            return
        for j, name in enumerate(TRUSTEES, start=1):
            priv, pub = crypto.new_ed25519()
            keystore.save("trustee", j, {"priv": priv, "pub": pub, "exams": {}})
            db.add(Trustee(id=j, name=name, pub=pub))
        db.commit()


def set_release_pub(release_pub: bytes, centre_ids: list[int]) -> None:
    for c in centre_ids:
        store = keystore.load("centre", c)
        if store["device"]["release_pub"] != release_pub:
            store["device"]["release_pub"] = release_pub
            keystore.save("centre", c, store)
