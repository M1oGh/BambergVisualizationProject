import html
import random
import string

import streamlit as st
import requests
import uuid

# Must be the first Streamlit call, otherwise the page crashes on load.
st.set_page_config(page_title="Hub · Bamberg Games", layout="wide")

# Deployment-specific URLs — edit these before shipping.
fastapi_link = "http://127.0.0.1:8000"
game_origin = "http://127.0.0.1:5500"
game3_origin = "http://127.0.0.1:8124"
marcel_origin = "http://127.0.0.1:8502"
bambergle_origin = "http://127.0.0.1:8504"
which_higher_origin = "http://127.0.0.1:8505"

# Look shared with game 3: warm paper background, navy ink, orange accent, monospace display type.
page_css = '''
<style>
@import url("https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600&family=JetBrains+Mono:wght@400;500;700&display=swap");

.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
  background-color: #f6f1ea;
}
.stApp, .stMarkdown, p {
  font-family: "Source Sans 3", sans-serif;
  color: #2b2f36;
}
h1.hub-title {
  font-family: "JetBrains Mono", monospace !important;
  font-weight: 700;
  color: #1d4a8c !important;
  margin: 0 0 1.25rem;
  padding: 0.5rem 0 0.75rem;
  overflow-wrap: anywhere;
}
</style>
'''

strm = '''
<style>
.button-link {
  position: relative;
  overflow: hidden;
  background-color: #faf6f0;
  border: 2px solid #d9d2c6;
  border-radius: 14px;
  color: #1d4a8c;
  font-family: "JetBrains Mono", monospace;
  font-weight: 700;
  /* every card the same height, text centred, so the grid lines up however the titles wrap */
  box-sizing: border-box;
  height: 140px;
  padding: 12px 25px 0;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  width: 100%;
  text-decoration: none !important;
  font-size: clamp(17px, 1.7vw, 25px); /* smaller on narrow windows, so titles stay on two lines */
  transition: border-color 0.15s ease, transform 0.1s ease;
}
.button-link::before {
  content: "";
  position: absolute;
  top: 8px;
  left: 18px;
  right: 18px;
  height: 4px;
  border-radius: 2px;
  background: #1d4a8c;
}
.button-link:hover {
  border-color: #e87722;
  color: #1d4a8c;
}
.button-link:hover::before {
  background: #e87722;
}
.button-link:active {
  transform: translateY(2px);
}
</style>
'''
if "sid" not in st.session_state:
    # sid is set in login (by design)
    # if this page is called directly, mark the sid as fall back session for later identification and deletion
    # username should reflect this with a placeholder too
    sid_param = st.query_params.get("sid")
    st.session_state.sid = sid_param if sid_param else f"fall-back-{uuid.uuid4()}"
    st.query_params["sid"] = st.session_state.sid

sid = st.session_state.sid
# Direct opens use a fall-back sid and skip the backend lookup.
use_fallback_sid = str(sid).startswith("fall-back-")

# get username
if not use_fallback_sid:
    res = requests.get(fastapi_link + "/users/by-sid/" + str(sid)).json()
    user_name = res.get("username")
else:
    user_name = "fall-back-user" + ''.join(random.choice(string.ascii_uppercase + string.digits) for _ in range(3))

game1_lnk = f'<a class="button-link" href="{game_origin}/game-1-solo/p_index.html?sid={sid}" target="_self" role="button">Play Location Guesser</a>'
game3_lnk = f'<a class="button-link" href="{game3_origin}/index.html?sid={sid}" target="_self" role="button">Play Cartogram Creator</a>'
sweeper_lnk = f'<a class="button-link" href="{marcel_origin}/?game=sweeper&sid={sid}" target="_self" role="button">Play Monument Sweeper</a>'
lie_lnk = f'<a class="button-link" href="{marcel_origin}/?game=lie&sid={sid}" target="_self" role="button">Play Block Lie</a>'
bambergle_lnk = f'<a class="button-link" href="{bambergle_origin}/?sid={sid}" target="_self" role="button">Play Bambergle</a>'
which_higher_lnk = f'<a class="button-link" href="{which_higher_origin}/?sid={sid}" target="_self" role="button">Play Which Is Higher</a>'

st.markdown(page_css, unsafe_allow_html=True)
# greeting with the player's name (escaped: it is user input rendered as HTML)
st.markdown(f'<h1 class="hub-title">Welcome to BambergVis Hub, {html.escape(str(user_name))}</h1>', unsafe_allow_html=True)

c1, c2, c3 = st.columns(3, gap="small")
with c1:
    st.markdown(strm + game1_lnk, unsafe_allow_html=True)
    st.markdown(strm + game3_lnk, unsafe_allow_html=True)

with c2:
    st.markdown(strm + sweeper_lnk, unsafe_allow_html=True)
    st.markdown(strm + lie_lnk, unsafe_allow_html=True)

with c3:
    st.markdown(strm + bambergle_lnk, unsafe_allow_html=True)
    st.markdown(strm + which_higher_lnk, unsafe_allow_html=True)
