import random
import string
import uuid
import re

import streamlit as st
import requests

# Deployment-specific URLs — edit these before shipping.
fastapi_link = "http://127.0.0.1:8000"
hub_link = "http://localhost:8501"

# Look shared with the hub and game 3: warm paper background, navy ink, orange accent, monospace display type.
start_style = '''
<style>
@import url("https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600&family=JetBrains+Mono:wght@400;500;700&display=swap");

.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
  background-color: #f6f1ea;
}
.stApp, .stMarkdown, p, label {
  font-family: "Source Sans 3", sans-serif;
  color: #2b2f36;
}
h1.login-title {
  font-family: "JetBrains Mono", monospace !important;
  font-weight: 700;
  color: #1d4a8c !important;
  margin: 0;
  padding: 0.5rem 0 0.75rem;
}
p.login-text {
  color: #2b2f36;
}
p.login-meta {
  font-family: "JetBrains Mono", monospace;
  font-size: 0.7rem;
  color: #5c6270;
  word-break: break-all;
}
p.login-error {
  font-family: "JetBrains Mono", monospace;
  font-size: 0.75rem;
  font-weight: 700;
  color: #c41c2c;
}
div[data-testid="stTextInput"] label p {
  font-family: "JetBrains Mono", monospace;
  font-size: 0.7rem;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: #1d4a8c;
}
div[data-testid="stTextInput"] input {
  font-family: "JetBrains Mono", monospace;
  background-color: #faf6f0;
  color: #0f2548;
}
div[data-baseweb="input"] {
  background-color: #faf6f0;
  border: 2px solid #d9d2c6;
  border-radius: 12px;
}
div[data-baseweb="input"]:focus-within {
  border-color: #e87722;
}
/* solid orange call-to-action with the offset "shadow plate" */
div.stButton > button {
  font-family: "JetBrains Mono", monospace;
  font-size: 0.8rem;
  font-weight: 700;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  background-color: #e87722;
  border: 2px solid #e87722;
  border-radius: 12px;
  color: #ffffff;
  padding: 12px 25px;
  width: 100%;
  box-shadow: 0 6px 0 #fbe9d9;
}
div.stButton > button p {
  color: inherit !important;
}
div.stButton > button:hover {
  background-color: #d56a18;
  border-color: #d56a18;
  color: #ffffff;
}
div.stButton > button:disabled {
  background-color: #faf6f0;
  border-color: #d9d2c6;
  color: #9a9a9a;
  box-shadow: none;
}
</style>
'''

def verify_name(name, usernames): 
   is_valid = re.fullmatch(r"[A-Za-z0-9]{3,15}", name) is not None
   not_exists =  name not in usernames
   return (is_valid and not_exists)



st.set_page_config(page_title="Login · Bamberg Games", layout="centered")

if "auto_name" not in st.session_state:
    st.session_state.auto_name = "".join(random.choice(string.ascii_letters) for _ in range(5))

if "sid" not in st.session_state:
    sid = st.query_params.get("sid")
    st.session_state.sid = sid if sid else str(uuid.uuid4())
    st.query_params["sid"] = st.session_state.sid

sid = st.session_state.sid

st.markdown(start_style, unsafe_allow_html=True)
st.markdown('<h1 class="login-title">Bamberg Visualization Games</h1>', unsafe_allow_html=True)
st.markdown('<p class="login-text">Pick a username to start your session.</p>', unsafe_allow_html=True)
# st.markdown(f'<p class="login-meta">SID: {sid}.</p>', unsafe_allow_html=True)


name_col, info_col = st.columns([3, 1], gap="small")
with name_col:
    username = st.text_input("Username", key="auto_name")


@st.cache_data(ttl=10)  # refetch at most every 10s
def get_usernames():
    return [u["username"] for u in requests.get(fastapi_link + "/users").json()]

usernames = get_usernames()
invalid_name = not verify_name(username, usernames)

if invalid_name:
    print("exists or too short")
    with info_col:
        st.markdown('<p class="login-error">Invalid Username</p>', unsafe_allow_html=True)
    
else:
    with info_col:
        st.markdown('<p class="login-error"></p>', unsafe_allow_html=True)


def startSession():
    try:
        requests.post(fastapi_link + "/users", json={"sid": sid, "username": username})
    except requests.RequestException:
        pass
    st.session_state.started = True

start_btn = st.button(label="Start", on_click=startSession, disabled=invalid_name)
if st.session_state.get("started"):
    st.markdown(
        f'<meta http-equiv="refresh" content="0;url={hub_link}?sid={sid}">',
        unsafe_allow_html=True,
    )
