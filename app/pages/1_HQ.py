"""HQ console. Page: P4. Functions from forge (P1), vault (P2) and ledger (P4)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `import forge` works however Streamlit starts

import streamlit as st

st.title("HQ console")
for step, todo in {
    "1. Question bank": "forge.bank.load_bank: items per topic and per setter",
    "2. Generate papers": "forge.assemble.assemble + forge.metrics.fairness_metrics: fairness charts",
    "3. Commit": "ledger.commit.commit: bank root, assignment root, checkpoint",
    "4. Package": "vault.package.package_all: one .glk per centre and variant",
    "5. Pre-positioning": "500 tiles: package acknowledged, or offline",
    "6. Release": "approvals 0/3 to 3/3, from vault.release.ready",
    "7. Offline code": "vault.release.offline_code: QR code plus byte breakdown (112 / 200)",
}.items():
    st.subheader(step)
    st.caption(f"TODO: {todo}")
