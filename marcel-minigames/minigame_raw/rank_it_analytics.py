"""Rank It results."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from backend.scores import fetch_events, fetch_results

ORANGE = "#E87722"
BLUE = "#1A4B8C"


def render() -> None:
    if st.button("← Back", key="rank_an_back"):
        st.session_state.rank_analytics_open = False
        st.rerun()

    st.markdown(
        """
        <div class="panel-title">Rank It results</div>
        <div class="panel-sub">
          How well players sort five Bamberg spots from cheapest to most
          expensive rent (€/m²).
        </div>
        """,
        unsafe_allow_html=True,
    )

    rows = fetch_results("rank_it")
    if not rows:
        st.info("No rounds yet.")
        return

    df = pd.DataFrame(rows)
    df["round"] = range(1, len(df) + 1)

    k1, k2, k3 = st.columns(3)
    k1.metric("Rounds played", len(df))
    k2.metric("Perfect rounds", int(df["won"].sum()))
    k3.metric("Avg. correct spots", f"{df['cleared'].mean():.1f} / 5")

    st.subheader("Correct spots")
    counts = df["cleared"].value_counts().reindex(range(6), fill_value=0)
    counts = counts.rename_axis("correct").reset_index(name="rounds")
    bar = alt.Chart(counts).mark_bar(color=ORANGE).encode(
        x=alt.X("correct:O", title="Correct positions (of 5)"),
        y=alt.Y("rounds:Q", title="Rounds"),
    )
    st.altair_chart(bar, width="stretch")

    st.subheader("Perfect rounds")
    df["perfect_rate"] = df["won"].rolling(5, min_periods=1).mean()
    line = alt.Chart(df).mark_line(color=BLUE, point=True).encode(
        x=alt.X("round:Q", title="Round"),
        y=alt.Y(
            "perfect_rate:Q",
            title="Perfect rate",
            scale=alt.Scale(domain=[0, 1]),
            axis=alt.Axis(format="%"),
        ),
    )
    st.altair_chart(line, width="stretch")

    events = fetch_events(df["id"].tolist())
    if not events:
        st.caption("No position data yet.")
        return

    ev = pd.DataFrame(events)
    ev["true_rank"] = ev["action"].astype(int)
    ev["guess_rank"] = ev["click_index"].astype(int)

    st.subheader("True position vs. guessed position")
    matrix = ev.groupby(["true_rank", "guess_rank"]).size().reset_index(name="n")
    heat = alt.Chart(matrix).mark_rect().encode(
        x=alt.X("guess_rank:O", title="Guessed position"),
        y=alt.Y("true_rank:O", title="True position", sort="descending"),
        color=alt.Color("n:Q", scale=alt.Scale(scheme="oranges"), title="Rounds"),
        tooltip=["true_rank", "guess_rank", "n"],
    )
    st.altair_chart(heat, width="stretch")

    st.subheader("Average guessed position")
    bias = ev.groupby("true_rank")["guess_rank"].mean().reset_index()
    tilted = alt.Chart(bias).mark_bar(color=BLUE).encode(
        x=alt.X("guess_rank:Q", title="Average guessed position", scale=alt.Scale(domain=[1, 5])),
        y=alt.Y("true_rank:O", title="True position", sort="descending"),
        tooltip=["true_rank", alt.Tooltip("guess_rank:Q", format=".2f")],
    )
    st.altair_chart(tilted, width="stretch")
