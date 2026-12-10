"""Trustee approval, opened on a phone over the hotspot. Page and functions: P2."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `import vault` works however Streamlit starts

import streamlit as st

st.title("Trustee approval")
st.caption("TODO (P2): trustee PIN, the release request (exam, slot, centres, variant), "
           "then Approve or Deny, calling vault.release.approve.")
