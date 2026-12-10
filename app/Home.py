"""GhostLock home page. Run from the repo root:  python -m streamlit run app/Home.py"""
import streamlit as st

st.set_page_config(page_title="GhostLock", page_icon="🔒", layout="wide")
st.title("🔒 GhostLock")
st.markdown(
    "Each centre gets its own paper. It stays encrypted until **people** (3 of 5 trustees), "
    "**place** (the centre's own key) and **time** (the release) agree. Offline centres open it "
    "with a 112-byte code. **LeakLens** traces any leak to a centre, a booklet or a setter, "
    "and says how sure it is."
)
st.markdown(
    """
| Page | What it shows | Owner |
|---|---|---|
| HQ | bank, paper generation, commitment, packages, release, offline code | P4 with P1 and P2 |
| Trustee | approve or deny a release (open it on a phone) | P2 |
| Centre | unlock and open the paper offline | P2 |
| Leak Lab | attribute a leak; simulator and calibration charts | P3 |
| Verify | check the commitment and catch edits | P4 |
"""
)
