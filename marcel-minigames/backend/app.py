"""Combined launcher: Monument Sweeper, Rank It, and Block Lie."""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT = Path(__file__).resolve().parent.parent
for _p in (str(_PROJECT), str(_PROJECT / "mingame_ai"), str(_PROJECT / "minigame_raw"), str(_PROJECT / "minigame_hybrid")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st

from backend.theme import THEME_CSS
from components import monument_sweeper
import lie_block
import rank_it

st.set_page_config(
    page_title="Bamberg Heritage Minigames",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(THEME_CSS, unsafe_allow_html=True)

game = {"sweeper": "Monument Sweeper", "rank": "Rank It", "lie": "Block Lie"}.get(
    st.query_params.get("game"), "Monument Sweeper"
)

if game == "Monument Sweeper":
    monument_sweeper.render()
elif game == "Rank It":
    rank_it.render()
else:
    lie_block.render()
