"""Leak Lab. Page and functions: P3."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `import leaklens` works however Streamlit starts

import streamlit as st

st.title("Leak Lab")
st.caption("TODO (P3): paste or upload a leak, run leaklens.attribute.attribute and show "
           "leaklens.report.render; below it, the simulator's accuracy and calibration charts "
           "from leaklens.simulate.evaluate.")
