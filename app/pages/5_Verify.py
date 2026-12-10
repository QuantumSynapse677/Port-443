"""Verify the commitment. Page and functions: P4."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `import ledger` works however Streamlit starts

import streamlit as st

st.title("Verify")
st.caption("TODO (P4): run ledger.verify.changed_leaves. Green if everything matches the "
           "commitment; red with the exact centre and variant if anything changed.")
