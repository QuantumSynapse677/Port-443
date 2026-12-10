"""Centre console, run on a second laptop with Wi-Fi off. Page and functions: P2."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `import vault` works however Streamlit starts

import streamlit as st

st.title("Centre: offline unlock")
st.caption("TODO (P2): two-PIN unlock, package check, then scan the QR code (st.camera_input + OpenCV) "
           "or paste the code, call vault.centre.open_paper, and preview the fingerprinted booklet.")
