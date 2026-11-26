"""Starts everything needed to play (backend, login, hub, the games) and opens the login page in the browser.

Players don't run this directly: start.bat (Windows) or start.sh (Mac/Linux) run it through uv, which sets up Python
and the packages from pyproject.toml first. Closing the window (or Ctrl+C) stops everything again.

The ports are fixed because the apps link to each other with these addresses; if one is taken, the launcher says so.
Server output goes to logs/<service>.log.
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HENRI = ROOT / "henri-minigames"
MARCEL = ROOT / "marcel-minigames"
MARVIN = ROOT / "marvin-minigames"  # his games read data.csv etc. by relative path and need his .streamlit/config.toml
LOGS = ROOT / "logs"
LOGIN_URL = "http://localhost:8503"
STARTUP_TIMEOUT_S = 120

PY = sys.executable
STREAMLIT = [PY, "-m", "streamlit", "run"]
STREAMLIT_OPTS = ["--server.headless", "true", "--server.address", "127.0.0.1", "--browser.gatherUsageStats", "false"]

# name, command, working folder, port, URL that answers once the service is up
SERVICES = [
    ("backend", [PY, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
     HENRI / "backend", 8000, "http://127.0.0.1:8000/docs"),
    ("login", STREAMLIT + ["login.py", "--server.port", "8503"] + STREAMLIT_OPTS,
     HENRI / "hub", 8503, "http://127.0.0.1:8503/_stcore/health"),
    ("hub", STREAMLIT + ["simple_hub.py", "--server.port", "8501"] + STREAMLIT_OPTS,
     HENRI / "hub", 8501, "http://127.0.0.1:8501/_stcore/health"),
    ("marcel-games", STREAMLIT + ["backend/app.py", "--server.port", "8502"] + STREAMLIT_OPTS,
     MARCEL, 8502, "http://127.0.0.1:8502/_stcore/health"),
    ("bambergle", STREAMLIT + ["Bambergle.py", "--server.port", "8504"] + STREAMLIT_OPTS,
     MARVIN, 8504, "http://127.0.0.1:8504/_stcore/health"),
    ("which-is-higher", STREAMLIT + ["WhichIsHigher.py", "--server.port", "8505"] + STREAMLIT_OPTS,
     MARVIN, 8505, "http://127.0.0.1:8505/_stcore/health"),
    ("game-1", [PY, "-m", "http.server", "5500", "--bind", "127.0.0.1"],
     HENRI, 5500, "http://127.0.0.1:5500/game-1-solo/p_index.html"),
    ("game-3", [PY, "-m", "http.server", "8124", "--bind", "127.0.0.1"],
     HENRI / "game-3-ai-assisted", 8124, "http://127.0.0.1:8124/index.html"),
]


def port_free(port: int) -> bool:
    """Whether nothing else listens on the port (checked by binding it briefly)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def responds(url: str) -> bool:
    """Whether the URL answers with a success status."""
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status < 400
    except Exception:
        return False


def check_marcel_data() -> None:
    """Warns when Marcel's census files are only Git LFS placeholders (e.g. a ZIP download without LFS); Block Lie
    needs them, everything else works without (Rank It's file is not in LFS)."""
    attributes = MARCEL / ".gitattributes"
    if not attributes.exists():
        return
    for line in attributes.read_text(encoding="utf-8").splitlines():
        if "filter=lfs" not in line:
            continue
        path = MARCEL / line.split(" filter=")[0]
        try:
            head = path.read_bytes()[:40] if path.exists() else b""
        except OSError:
            head = b""
        if not head or head.startswith(b"version https://git-lfs"):
            print("NOTE: the census data for 'Block Lie' is missing (Git LFS files were not downloaded).")
            print("      That game will not work; all other games do.\n")
            return


def tail(path: Path, lines: int = 15) -> str:
    """Last lines of a log file, for error messages."""
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def stop(procs: list[subprocess.Popen]) -> None:
    """Stops all started services."""
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()


def main() -> int:
    """Checks, starts all services, waits until they answer, opens the browser and keeps running until stopped."""
    print("Bamberg mini-games\n")
    busy = [(name, port) for name, _, _, port, _ in SERVICES if not port_free(port)]
    if busy:
        print("Cannot start: these ports are already in use:")
        for name, port in busy:
            print(f"  {port} (needed for {name})")
        print("\nIs the game already running in another window? Close it (or the other program) and try again.")
        return 1
    check_marcel_data()
    LOGS.mkdir(exist_ok=True)
    procs: list[subprocess.Popen] = []
    # UTF-8 mode: files opened without an explicit encoding (e.g. Block Lie's templates.json) are read as UTF-8 on
    # every system, not in the Windows default code page, which garbles "€" and "²".
    env = {**os.environ, "PYTHONUTF8": "1"}
    try:
        for name, cmd, cwd, _, _ in SERVICES:
            log = open(LOGS / f"{name}.log", "w", encoding="utf-8")
            procs.append(subprocess.Popen(cmd, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, env=env))
        print("Starting", end="", flush=True)
        pending = {name: (url, p) for (name, _, _, _, url), p in zip(SERVICES, procs)}
        deadline = time.time() + STARTUP_TIMEOUT_S
        while pending:
            for name, (url, p) in list(pending.items()):
                if p.poll() is not None:
                    print(f"\n\n'{name}' stopped while starting. Last lines of logs/{name}.log:\n")
                    print(tail(LOGS / f"{name}.log"))
                    return 1
                if responds(url):
                    del pending[name]
            if time.time() > deadline:
                print(f"\n\nStill waiting for: {', '.join(pending)}. See the files in the logs folder.")
                return 1
            print(".", end="", flush=True)
            time.sleep(1)
        print(f"\n\nReady! Opening {LOGIN_URL} in your browser.")
        webbrowser.open(LOGIN_URL)
        print("If no browser window opens, copy that address into your browser.")
        print("\nKeep this window open while playing. Close it (or press Ctrl+C) to stop.\n")
        while True:
            for (name, *_), p in zip(SERVICES, procs):
                if p.poll() is not None:
                    print(f"'{name}' stopped unexpectedly. Last lines of logs/{name}.log:\n")
                    print(tail(LOGS / f"{name}.log"))
                    return 1
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopping...")
        return 0
    finally:
        stop(procs)


if __name__ == "__main__":
    sys.exit(main())
