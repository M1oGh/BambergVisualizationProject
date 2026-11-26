"""Shared Bamberg eggshell theme for Monument Sweeper and Rank It."""

THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;700&display=swap');

:root {
  --bg: #F5F1E8;
  --panel: #FAF6EF;
  --border: #D9D0C2;
  --text: #1A1F2B;
  --muted: #5C6B80;
  --white: #FAF6EF;
  --orange: #E87722;
  --blue: #1A4B8C;
  --hard: #0B1F3A;
}

html, body, [data-testid="stAppViewContainer"] {
  background: var(--bg) !important;
  color: var(--text);
  font-family: 'IBM Plex Sans', sans-serif;
}

[data-testid="stHeader"] { background: #F5F1E8; }

[data-testid="stSidebar"] {
  background: #FAF6EF;
  border-right: 1px solid var(--border);
}

[data-testid="stSidebar"] * { color: var(--text) !important; }

.panel-title {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.75rem;
  font-weight: 700;
  letter-spacing: 0.02em;
  color: var(--blue);
  margin-bottom: 0.35rem;
}

.panel-sub {
  color: var(--muted);
  font-size: 0.95rem;
  line-height: 1.45;
  margin-bottom: 1.4rem;
}

.stat-label {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.72rem;
  letter-spacing: 0.18em;
  color: var(--blue);
  margin-bottom: 0.25rem;
}

.stat-value {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.6rem;
  font-weight: 700;
  color: var(--text);
  margin-bottom: 0.5rem;
}

.stat-value .muted { color: var(--muted); font-size: 0.85rem; font-weight: 500; }

.lives {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  margin-bottom: 1rem;
}
.lives-ok { color: var(--orange); }
.lives-warn { color: var(--orange); }
.lives-dead { color: #C5CDD8; }
.life-heart {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.life-minus {
  position: absolute;
  top: -14px;
  left: 50%;
  transform: translateX(-50%);
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.72rem;
  font-weight: 700;
  color: var(--orange);
  animation: life-minus-up 0.7s ease forwards;
}
.life-pop-out {
  animation: life-out 0.75s ease forwards;
}
@keyframes life-out {
  0% { transform: scale(1); opacity: 1; }
  35% { transform: scale(1.35); opacity: 1; }
  100% { transform: scale(0.45) translateY(-10px); opacity: 0.25; }
}
@keyframes life-minus-up {
  0% { opacity: 0; transform: translateX(-50%) translateY(6px); }
  25% { opacity: 1; }
  100% { opacity: 0; transform: translateX(-50%) translateY(-16px); }
}

.st-key-ms_map_tutorial button {
  font-size: 0.8rem !important;
  padding: 0.22rem 0.65rem !important;
  min-height: 2rem !important;
  background: #FAF6EF !important;
  border: 1px solid var(--blue) !important;
  color: var(--blue) !important;
}

.ui-ico {
  display: inline-block;
  vertical-align: middle;
  flex-shrink: 0;
}

.mini-kicker {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.68rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--orange);
  margin: 0.15rem 0 0.4rem;
}

.dist-list {
  width: 100%;
  border-collapse: collapse;
  border: 1px solid var(--border);
  background: #FAF6EF;
  border-radius: 10px;
  padding: 0.35rem 0.55rem;
  margin: 0.45rem 0 0.85rem;
}
.dist-list td {
  padding: 0.2rem 0.35rem;
  font-size: 0.82rem;
  vertical-align: baseline;
}
.dist-list td:first-child { color: var(--text); }
.dist-list td:last-child {
  font-family: 'IBM Plex Mono', monospace;
  color: var(--muted);
  text-align: right;
  white-space: nowrap;
}

.hint-box {
  border: 1px solid var(--border);
  background: #FAF6EF;
  padding: 0.9rem 1rem;
  border-radius: 8px;
  margin: 1rem 0 1.2rem;
  color: var(--muted);
  font-size: 0.88rem;
  line-height: 1.5;
}
.hint-box .stat-label {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}

.toast {
  border-radius: 8px;
  padding: 0.9rem 1rem;
  margin: 0.8rem 0 1rem;
  font-size: 0.95rem;
}
.toast-ok {
  border: 1px solid rgba(232,119,34,0.45);
  background: rgba(232,119,34,0.08);
  color: var(--text);
}
.toast-bad {
  border: 1px solid rgba(26,75,140,0.35);
  background: rgba(26,75,140,0.08);
  color: var(--text);
}
.denied-stamp {
  display: inline-block;
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  font-size: 1.4rem;
  color: var(--orange);
  border: 3px solid var(--orange);
  padding: 0.15rem 0.6rem;
  transform: rotate(-6deg);
  margin-bottom: 0.5rem;
  letter-spacing: 0.12em;
}
.end-banner { font-weight: 700; text-align: center; }

.zone-card {
  border: 1px solid var(--border);
  background: #FAF6EF;
  border-radius: 10px;
  padding: 0.85rem 0.95rem 0.75rem;
  margin: 0.2rem 0 1.1rem;
}
.zone-head {
  display: flex;
  align-items: flex-start;
  gap: 0.7rem;
  margin-bottom: 0.85rem;
}
.zone-pin { font-size: 1.35rem; line-height: 1.2; }
.zone-district {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.68rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--muted);
}
.zone-street {
  font-size: 1.05rem;
  font-weight: 700;
  color: var(--text);
  margin-top: 0.1rem;
}
.zone-mark {
  font-size: 0.82rem;
  color: var(--muted);
  margin-top: 0.15rem;
}
.zone-stats {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 0.7rem;
}
.zone-chip {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  background: #EFE8D8;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 0.45rem 0.4rem;
  font-size: 1.05rem;
}
.zone-chip b {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.15rem;
  color: var(--text);
}
.zone-mark .ui-ico { margin-right: 0.3rem; }

.map-caption {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.7rem;
  letter-spacing: 0.12em;
  color: var(--muted);
  margin-bottom: 0.4rem;
}

.rank-pole {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.75rem;
  letter-spacing: 0.22em;
  color: var(--muted);
  text-align: center;
  margin: 0.75rem 0;
}

.diff-picker-label {
  font-size: 0.82rem;
  letter-spacing: 0.22em;
  margin: 0.35rem 0 0.85rem;
}

.diff-blurb {
  color: var(--text);
  font-size: 0.95rem;
  line-height: 1.45;
  margin: 0.35rem 0 0.55rem;
}

.diff-meta {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.82rem;
  color: var(--muted);
}

.diff-pick-wrap {
  height: 100%;
}
.diff-card {
  display: flex;
  flex-direction: column;
  min-height: 248px;
  border: 2px solid var(--border);
  background: #FAF6EF;
  border-radius: 16px 16px 0 0;
  padding: 1.4rem 1.25rem 1.2rem;
  margin-bottom: 0;
  opacity: 1;
  box-shadow: 0 8px 0 rgba(26, 31, 43, 0.04);
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease, background 0.18s ease;
}
.diff-card::before {
  content: "";
  display: block;
  height: 6px;
  border-radius: 99px;
  margin: 0 0 1rem;
  background: var(--border);
}
.diff-card.easy::before { background: var(--blue); }
.diff-card.medium::before { background: var(--orange); }
.diff-card.hard::before { background: var(--hard); }
.diff-card.tutorial::before {
  background: repeating-linear-gradient(
    90deg,
    var(--orange) 0 10px,
    transparent 10px 16px
  );
}
.diff-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.7rem;
  margin-bottom: 1.15rem;
}
.diff-card-name {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.95rem;
  font-weight: 700;
  letter-spacing: 0.02em;
  color: var(--text);
  line-height: 1.1;
  margin-bottom: 0.35rem;
}
.diff-card-tag {
  color: var(--text);
  font-size: 1.02rem;
  font-weight: 600;
  line-height: 1.3;
  margin-bottom: 0.55rem;
}
.diff-card-stats {
  margin-top: auto;
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.78rem;
  letter-spacing: 0.04em;
  color: var(--muted);
}
.diff-card.selected {
  transform: translateY(-3px);
  box-shadow: 0 14px 28px rgba(26, 31, 43, 0.08);
}
.diff-card.selected.easy {
  border-color: var(--blue);
  background: #E7EDF6;
  box-shadow: 0 0 0 4px rgba(26,75,140,0.16), 0 14px 28px rgba(26,75,140,0.12);
}
.diff-card.selected.medium {
  border-color: var(--orange);
  background: #FBEFE4;
  box-shadow: 0 0 0 4px rgba(232,119,34,0.18), 0 14px 28px rgba(232,119,34,0.12);
}
.diff-card.selected.hard {
  border-color: var(--hard);
  background: #E8EAF0;
  box-shadow: 0 0 0 4px rgba(11,31,58,0.16), 0 14px 28px rgba(11,31,58,0.12);
}
.diff-card.selected.tutorial {
  border-color: var(--orange);
  background: #FBEFE4;
  box-shadow: 0 0 0 4px rgba(232,119,34,0.18), 0 14px 28px rgba(232,119,34,0.12);
}
[data-testid="stVerticalBlock"]:has(.diff-pick-wrap):hover .diff-card:not(.selected) {
  transform: translateY(-3px);
  border-color: #C9BFAE;
  box-shadow: 0 12px 22px rgba(26, 31, 43, 0.08);
}
.diff-pick-tag {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  text-align: right;
  min-height: 0.9rem;
  color: var(--muted);
  white-space: nowrap;
}
.diff-card.selected .diff-pick-tag { color: var(--orange); }
.diff-card.selected.easy .diff-pick-tag { color: var(--blue); }
.diff-card.selected.hard .diff-pick-tag { color: var(--hard); }
.diff-tutorial-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 32px;
  border-radius: 8px;
  border: 2px solid var(--orange);
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  font-size: 1.25rem;
  color: var(--orange);
  background: rgba(232,119,34,0.08);
}
.you-start {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--blue);
  border: 3px solid var(--orange);
  background: #FBEFE4;
  padding: 0.7rem 0.9rem;
  text-align: center;
  border-radius: 8px;
  margin: 0.85rem 0 0.85rem;
}
.you-start span {
  color: var(--orange);
  text-transform: uppercase;
}
.tut-board {
  border: 1px solid var(--border);
  border-radius: 16px;
  overflow: hidden;
  background: #EFE8D8;
  margin: 0.55rem 0 0.7rem;
  box-shadow: 0 10px 0 rgba(26, 31, 43, 0.04);
}
.tut-svg { display: block; }
.tut-title {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.25rem;
  font-weight: 700;
  color: var(--blue);
  margin: 0.85rem 0 0.35rem;
}
.tut-copy {
  color: var(--text);
  font-size: 1.02rem;
  line-height: 1.55;
  margin-bottom: 1.15rem;
}
.tut-steps {
  display: flex;
  gap: 0.4rem;
  margin-top: 0.35rem;
}
.tut-steps span {
  width: 1.85rem;
  height: 1.85rem;
  border-radius: 50%;
  border: 1.5px solid var(--border);
  color: var(--muted);
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.78rem;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.tut-steps span.on {
  background: var(--blue);
  border-color: var(--blue);
  color: #FAF6EF;
}
.tut-key {
  display: flex;
  flex-wrap: wrap;
  gap: 0.7rem 1.15rem;
  padding: 0.7rem 0.2rem 0.15rem;
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.72rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
}
.tut-key span {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
}
.tut-key i.tk {
  width: 0.95rem;
  height: 0.95rem;
  border-radius: 3px;
  display: inline-block;
  border: 2px solid #FAF6EF;
}
.tk.hidden { background: rgba(26,75,140,0.22); }
.tk.safe { background: var(--orange); }
.tk.mine { background: var(--blue); box-shadow: 0 0 0 1.5px var(--orange); }
.tk.num {
  width: 1.15rem;
  height: 1.15rem;
  border-radius: 50%;
  background: var(--orange);
  color: #FAF6EF;
  font-size: 0.68rem;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  letter-spacing: 0;
  border: 0;
}

div[class*="st-key-ms_diff_widget_btn_"] {
  margin-top: -2px;
}
div[class*="st-key-ms_diff_widget_btn_"] button {
  min-height: 3.15rem !important;
  font-family: 'IBM Plex Mono', monospace !important;
  font-size: 0.95rem !important;
  font-weight: 700 !important;
  letter-spacing: 0.12em !important;
  text-transform: uppercase !important;
  border-radius: 0 0 16px 16px !important;
  border-width: 2px !important;
}
.st-key-ms_diff_widget_btn_Easy button { border-color: var(--blue) !important; color: var(--blue) !important; }
.st-key-ms_diff_widget_btn_Medium button { border-color: var(--orange) !important; color: var(--orange) !important; }
.st-key-ms_diff_widget_btn_Hard button { border-color: var(--hard) !important; color: var(--hard) !important; }
.st-key-ms_diff_widget_btn_Tutorial button {
  border-color: var(--orange) !important;
  color: var(--orange) !important;
}
div[class*="st-key-ms_diff_widget_btn_"] button[data-testid="baseButton-primary"] {
  font-weight: 800 !important;
  background: #FAF6EF !important;
  box-shadow: 0 0 0 3px rgba(232,119,34,0.22) !important;
}
.st-key-ms_diff_widget_btn_Easy button[data-testid="baseButton-primary"] {
  background: #E7EDF6 !important;
  border-color: var(--blue) !important;
  color: var(--blue) !important;
  box-shadow: 0 0 0 3px rgba(26,75,140,0.18) !important;
}
.st-key-ms_diff_widget_btn_Medium button[data-testid="baseButton-primary"] {
  background: #FBEFE4 !important;
  border-color: var(--orange) !important;
  color: var(--orange) !important;
  box-shadow: 0 0 0 3px rgba(232,119,34,0.22) !important;
}
.st-key-ms_diff_widget_btn_Hard button[data-testid="baseButton-primary"] {
  background: #E8EAF0 !important;
  border-color: var(--hard) !important;
  color: var(--hard) !important;
  box-shadow: 0 0 0 3px rgba(11,31,58,0.18) !important;
}

.diff-bars {
  display: flex;
  gap: 7px;
  align-items: stretch;
  width: 78px;
  height: 28px;
  letter-spacing: 0;
}
.diff-bars.mini {
  display: inline-flex;
  height: 10px;
  width: 42px;
  gap: 3px;
  margin-left: 0.65rem;
  vertical-align: middle;
}
.diff-bar {
  flex: 1;
  border-radius: 4px;
  background: #E8E2D6;
  border: 1px solid #D5DCE6;
}
.diff-bars.easy .diff-bar.on {
  background: #FAF6EF;
  border-color: var(--blue);
  box-shadow: inset 0 0 0 1px var(--blue);
}
.diff-bars.medium .diff-bar.on {
  background: var(--orange);
  border-color: var(--orange);
}
.diff-bars.hard .diff-bar.on {
  background: var(--hard);
  border-color: var(--hard);
}

.diff-badge {
  display: inline-flex;
  align-items: center;
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--blue);
  border: 1px solid var(--blue);
  background: #EFE8D8;
  padding: 0.28rem 0.6rem;
  border-radius: 4px;
  margin: 0 0 1.1rem;
}
.diff-badge.medium {
  color: var(--orange);
  border-color: var(--orange);
  background: rgba(232,119,34,0.08);
}
.diff-badge.hard {
  color: var(--blue);
  border-color: var(--blue);
  background: rgba(26,75,140,0.08);
}

.st-key-ms_back button {
  background: #FAF6EF !important;
  border: 1px solid var(--blue) !important;
  color: var(--blue) !important;
  font-weight: 700 !important;
}
.st-key-ms_hint_open button {
  background: #FAF6EF !important;
  border: 1px solid var(--orange) !important;
  color: var(--orange) !important;
  font-weight: 700 !important;
  letter-spacing: 0.08em !important;
}
.st-key-ms_hint_open button:hover:not(:disabled) {
  background: rgba(232,119,34,0.08) !important;
  border-color: var(--orange) !important;
  color: var(--orange) !important;
}
.st-key-ms_hint_yes button {
  background: #FAF6EF !important;
  border: 1px solid var(--orange) !important;
  color: var(--orange) !important;
}
.st-key-ms_tool_flag button[kind="primary"],
.st-key-ms_tool_flag button[data-testid="baseButton-primary"] {
  background: #FAF6EF !important;
  border: 1px solid var(--orange) !important;
  color: var(--orange) !important;
}

.hint-confirm {
  text-align: center;
  padding: 0.2rem 0 0.6rem;
}
.hint-confirm-ico { margin-bottom: 0.65rem; }
.hint-confirm p {
  color: var(--text);
  font-size: 0.95rem;
  line-height: 1.45;
  margin: 0 0 0.55rem;
}
.hint-confirm-cost {
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--orange) !important;
  text-transform: uppercase;
}

div[data-testid="stDialog"] > div:first-child,
div[role="dialog"] {
  background: #FAF6EF !important;
  border: 1px solid var(--orange) !important;
}

[data-testid="stProgressBar"] > div > div > div > div {
  background-color: var(--orange) !important;
}

.stButton > button {
  background: #FAF6EF !important;
  border: 1px solid var(--blue) !important;
  color: var(--blue) !important;
}
.stButton > button[kind="primary"],
.stButton > button[data-testid="baseButton-primary"] {
  background: #FAF6EF !important;
  border: 1px solid var(--orange) !important;
  color: var(--orange) !important;
}
.stButton > button:hover {
  border-color: var(--orange) !important;
  color: var(--orange) !important;
}

iframe[title="streamlit_folium.st_folium"] {
  border: 1px solid var(--border);
  border-radius: 10px;
}

[data-testid="stVerticalBlockBorderWrapper"] {
  background: #FAF6EF !important;
  border: 1px solid var(--border) !important;
  border-radius: 18px !important;
  box-shadow: 0 10px 0 rgba(26, 31, 43, 0.04);
}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"] {
  background: transparent !important;
}

.st-key-ms_an_back button,
.st-key-ms_an_back_foot button {
  min-height: 2.9rem !important;
  font-family: 'IBM Plex Mono', monospace !important;
  font-weight: 700 !important;
  letter-spacing: 0.1em !important;
  text-transform: uppercase !important;
}
.st-key-ms_an_prev button,
.st-key-ms_an_next button {
  min-height: 4.4rem !important;
  font-size: 1.7rem !important;
  font-weight: 700 !important;
  border-radius: 16px !important;
}
.st-key-ms_lobby_start button,
.st-key-ms_lobby_analytics button {
  min-height: 3.55rem !important;
  font-family: 'IBM Plex Mono', monospace !important;
  font-weight: 700 !important;
  letter-spacing: 0.16em !important;
  text-transform: uppercase !important;
  font-size: 0.95rem !important;
  border-radius: 14px !important;
  border-width: 0 !important;
}
.st-key-ms_lobby_start button,
.st-key-ms_lobby_start button[kind="primary"],
.st-key-ms_lobby_start button[data-testid="baseButton-primary"] {
  background: var(--orange) !important;
  color: #FAF6EF !important;
  box-shadow: 0 10px 0 rgba(232,119,34,0.22);
}
.st-key-ms_lobby_start button:hover {
  filter: brightness(1.05);
  color: #FAF6EF !important;
  border-color: transparent !important;
}
.st-key-ms_lobby_analytics button {
  margin-top: 0.55rem;
  background: var(--blue) !important;
  color: #FAF6EF !important;
  box-shadow: 0 10px 0 rgba(26,75,140,0.18);
}
.st-key-ms_lobby_analytics button:hover {
  filter: brightness(1.08);
  color: #FAF6EF !important;
  border-color: transparent !important;
}
.st-key-ms_tut_close button,
.st-key-ms_tut_next button {
  min-height: 3.1rem !important;
  font-family: 'IBM Plex Mono', monospace !important;
  font-weight: 700 !important;
  letter-spacing: 0.1em !important;
  text-transform: uppercase !important;
}

.tpl-hero { text-align: center; padding: 0.55rem 0 0.85rem; }
.tpl-hero .kicker {
  font-family: 'IBM Plex Mono', monospace;
  letter-spacing: 0.22em;
  font-size: 0.72rem;
  color: var(--orange);
  text-transform: uppercase;
}
.tpl-hero .num {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 2.15rem;
  font-weight: 700;
  color: var(--blue);
  line-height: 1.15;
}
.tpl-hero .sub {
  color: var(--muted);
  font-size: 0.82rem;
  margin-top: 0.15rem;
}

.kpi-delta {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.78rem;
  color: var(--muted);
  margin-top: 0.15rem;
}
.kpi-delta.up { color: var(--orange); }
.kpi-delta.down { color: var(--blue); }

.an-empty {
  color: var(--muted);
  font-size: 0.88rem;
  text-align: center;
  padding: 1.6rem 0.5rem;
}

.an-why {
  color: var(--muted);
  font-size: 0.82rem;
  line-height: 1.45;
  margin: 0.2rem 0 0.75rem;
}
.an-hint {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.68rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--orange);
  margin: -0.35rem 0 0.65rem;
}

.roof-stat {
  display: flex;
  justify-content: space-between;
  gap: 0.8rem;
  padding: 0.45rem 0;
  border-bottom: 1px solid var(--border);
  font-size: 0.92rem;
}
.roof-stat:last-child { border-bottom: 0; }
.roof-stat b {
  font-family: 'IBM Plex Mono', monospace;
  color: var(--text);
}

.hot-chip {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  padding: 0.15rem 0.1rem 0.35rem;
}
.hot-chip.selected .hot-title { color: var(--orange); }
.hot-rank {
  width: 1.55rem;
  height: 1.55rem;
  border-radius: 50%;
  background: var(--blue);
  color: #FAF6EF;
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  font-size: 0.72rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 10px rgba(11,31,58,0.18);
  margin-right: 0.35rem;
  vertical-align: middle;
}
.hot-rank.mine { background: var(--orange); }
.hot-body { flex: 1; min-width: 0; }
.hot-title {
  font-weight: 650;
  font-size: 0.92rem;
  display: flex;
  justify-content: space-between;
  gap: 0.5rem;
  align-items: baseline;
}
.hot-title span {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.64rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
  font-weight: 500;
  white-space: nowrap;
}
.hot-meter {
  margin-top: 0.32rem;
  height: 7px;
  border-radius: 99px;
  background: #EFE8D8;
  overflow: hidden;
  max-width: 100%;
}
.hot-meter i {
  display: block;
  height: 100%;
  border-radius: 99px;
  background: linear-gradient(90deg, var(--blue), #3d6eae 40%, var(--orange));
}
.hot-chip.mine .hot-meter i {
  background: linear-gradient(90deg, #F4B183, var(--orange));
}
.hot-n {
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  color: var(--text);
  min-width: 2.6rem;
  text-align: right;
  font-size: 0.95rem;
}
.map-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem 0.7rem;
  font-size: 0.68rem;
  color: var(--muted);
  font-family: 'IBM Plex Mono', monospace;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin-bottom: 0.45rem;
}
.map-legend span {
  display: inline-flex;
  align-items: center;
  gap: 0.32rem;
}
.map-legend i.lg {
  width: 0.72rem;
  height: 0.72rem;
  border-radius: 99px;
  display: inline-block;
  background: var(--orange);
}
.lg.pin-b { background: var(--blue); }
.lg.you {
  background: transparent;
  border: 2px solid var(--blue);
  border-radius: 2px;
  height: 0.62rem;
  width: 0.62rem;
}
.lg.sel {
  background: transparent;
  border: 2px solid var(--orange);
  height: 0.62rem;
  width: 0.62rem;
}
.phase-split {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.75rem;
  margin: 0.15rem 0 0.75rem;
}
.phase-card {
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 0.9rem 0.85rem 0.8rem;
  background: #F7F1E6;
}
.phase-card.open { border-color: rgba(232,119,34,0.5); }
.phase-card.later { border-color: rgba(26,75,140,0.45); }
.phase-card .n {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 1.85rem;
  font-weight: 700;
  line-height: 1;
  color: var(--orange);
}
.phase-card.later .n { color: var(--blue); }
.phase-card .l {
  margin-top: 0.3rem;
  font-size: 0.68rem;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--muted);
  font-family: 'IBM Plex Mono', monospace;
}
[class*="st-key-ms_hot_"] button {
  min-width: 0 !important;
  padding: 0.4rem 0 !important;
  border-radius: 999px !important;
  font-family: 'IBM Plex Mono', monospace !important;
  font-weight: 700 !important;
  font-size: 1rem !important;
}

.kpi-tile {
  display: flex;
  align-items: flex-start;
  gap: 0.7rem;
  margin-bottom: 0.35rem;
}
.kpi-ico {
  width: 2.55rem;
  height: 2.55rem;
  border-radius: 12px;
  background: rgba(26,75,140,0.1);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.kpi-svg { display: block; }
.kpi-why {
  margin: 0.12rem 0 0 !important;
  font-size: 0.78rem !important;
  line-height: 1.35 !important;
}
.kpi-num {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 2.35rem;
  font-weight: 700;
  color: var(--blue);
  line-height: 1.05;
  letter-spacing: -0.03em;
}
.kpi-num span {
  font-size: 1rem;
  font-weight: 500;
  color: var(--muted);
  letter-spacing: 0;
}

.roof-legend {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 0.75rem;
  margin: 0.85rem 0 0.55rem;
  padding: 0.85rem 0.95rem;
  background: #F7F1E6;
  border: 1px solid var(--border);
  border-radius: 14px;
}
.rl-item {
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
}
.rl-item b {
  display: block;
  font-family: 'IBM Plex Mono', monospace;
  font-size: 0.78rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text);
}
.rl-item span {
  display: block;
  font-size: 0.78rem;
  color: var(--muted);
  line-height: 1.35;
  margin-top: 0.1rem;
}
.rl {
  width: 1.15rem;
  height: 1.15rem;
  border-radius: 50%;
  display: inline-block;
  margin-top: 0.15rem;
  flex-shrink: 0;
}
.rl.orange { background: var(--orange); box-shadow: 0 0 0 3px rgba(232,119,34,0.18); }
.rl.blue { background: var(--blue); box-shadow: 0 0 0 3px rgba(26,75,140,0.16); }
.rl-num {
  width: 1.45rem;
  height: 1.45rem;
  border-radius: 50%;
  background: var(--orange);
  color: #FAF6EF;
  font-family: 'IBM Plex Mono', monospace;
  font-weight: 700;
  font-size: 0.78rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: 0.05rem;
  box-shadow: 0 4px 10px rgba(11,31,58,0.18);
}

.st-key-ms_an_layer {
  margin: 0.15rem 0 1rem;
}
.st-key-ms_an_layer [data-testid="stSegmentedControl"] > div,
div[data-testid="stSegmentedControl"] {
  background: #EFE8D8 !important;
  border: 1px solid var(--border) !important;
  border-radius: 14px !important;
  padding: 0.28rem !important;
  gap: 0.28rem !important;
}
.st-key-ms_an_layer button,
div[data-testid="stSegmentedControl"] button {
  min-height: 2.55rem !important;
  flex: 1 1 0 !important;
  min-width: 0 !important;
  padding: 0 0.35rem !important;
  border-radius: 10px !important;
  font-family: 'IBM Plex Mono', monospace !important;
  font-size: 0.7rem !important;
  font-weight: 700 !important;
  letter-spacing: 0.04em !important;
  text-transform: uppercase !important;
  border: 0 !important;
  background: transparent !important;
  color: var(--muted) !important;
}
.st-key-ms_an_layer button[aria-checked="true"],
.st-key-ms_an_layer button[kind="segmented_controlActive"],
div[data-testid="stSegmentedControl"] button[aria-checked="true"] {
  background: var(--blue) !important;
  color: #FAF6EF !important;
  box-shadow: 0 4px 0 rgba(26,75,140,0.2);
}
</style>
"""
