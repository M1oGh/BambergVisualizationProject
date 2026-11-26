"""Difficulty picker: Easy / Medium / Hard, plus a Tutorial that opens a separate board."""

from __future__ import annotations

import streamlit as st

BAR_COUNTS = {"Easy": 1, "Medium": 2, "Hard": 3}
ACCENTS = {"Easy": "easy", "Medium": "medium", "Hard": "hard"}
CARD_COPY = {
    "Easy": {
        "tagline": "Full satellite photo",
        "stats": "3 lives · 16–22 roofs",
    },
    "Medium": {
        "tagline": "Faded satellite overlay",
        "stats": "2 lives · 24–32 roofs",
    },
    "Hard": {
        "tagline": "Grey map only",
        "stats": "1 life · 34–44 roofs",
    },
}


def bars_html(level: str, *, mini: bool = False) -> str:
    filled = BAR_COUNTS.get(level, 2)
    accent = ACCENTS.get(level, "medium")
    size = " mini" if mini else ""
    cells = "".join(
        f'<span class="diff-bar{" on" if i < filled else ""}"></span>' for i in range(3)
    )
    return f'<span class="diff-bars{size} {accent}">{cells}</span>'


def badge_html(level: str, extra: str = "") -> str:
    suffix = f" · {extra}" if extra else ""
    return (
        f'<div class="diff-badge {ACCENTS.get(level, "medium")}">'
        f"<span>{level}{suffix}</span>{bars_html(level, mini=True)}"
        f"</div>"
    )


def render_picker(state_key: str, *, default: str = "Medium") -> str:
    """Three difficulty cards plus Tutorial. Tutorial opens a separate screen."""
    if state_key not in st.session_state:
        st.session_state[state_key] = default
    if st.session_state[state_key] not in ("Easy", "Medium", "Hard"):
        st.session_state[state_key] = default

    current = st.session_state[state_key]
    st.markdown(
        '<div class="stat-label diff-picker-label">Choose difficulty</div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(4, gap="medium")

    for col, name in zip(cols, ("Easy", "Medium", "Hard")):
        selected = name == current
        sel_cls = " selected" if selected else ""
        copy = CARD_COPY[name]
        status = "Selected" if selected else "Select"
        with col:
            st.markdown(
                f"""
                <div class="diff-pick-wrap">
                  <div class="diff-card {ACCENTS[name]}{sel_cls}">
                    <div class="diff-card-top">
                      {bars_html(name)}
                      <div class="diff-pick-tag">{status}</div>
                    </div>
                    <div class="diff-card-name">{name}</div>
                    <div class="diff-card-tag">{copy["tagline"]}</div>
                    <div class="diff-card-stats">{copy["stats"]}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                "Selected" if selected else "Select",
                key=f"{state_key}_btn_{name}",
                use_container_width=True,
                type="primary" if selected else "secondary",
            ):
                st.session_state[state_key] = name
                st.rerun()

    with cols[3]:
        st.markdown(
            """
            <div class="diff-pick-wrap">
              <div class="diff-card tutorial">
                <div class="diff-card-top">
                  <span class="diff-tutorial-mark">?</span>
                  <div class="diff-pick-tag">Guide</div>
                </div>
                <div class="diff-card-name">Tutorial</div>
                <div class="diff-card-tag">How to play</div>
                <div class="diff-card-stats">Interactive walkthrough</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button(
            "Open guide",
            key=f"{state_key}_btn_Tutorial",
            use_container_width=True,
            type="secondary",
        ):
            st.session_state.ms_tutorial_open = True
            st.session_state.ms_tutorial_step = 0
            st.rerun()

    return st.session_state[state_key]
