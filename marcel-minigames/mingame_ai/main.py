"""Monument Sweeper: Bamberg heritage Minesweeper on a real GIS map."""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT = Path(__file__).resolve().parent.parent
_GAME = Path(__file__).resolve().parent
for _p in (str(_PROJECT), str(_GAME)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st

from backend.theme import THEME_CSS
from components import monument_sweeper

st.set_page_config(
    page_title="Monument Sweeper",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(THEME_CSS, unsafe_allow_html=True)
monument_sweeper.render()
