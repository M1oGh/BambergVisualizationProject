# Bamberg Mini-Games

Browser-based mini-games set in / inspired by the city of Bamberg. Each of the three team members builds their own games, each with a deliberately different level of AI (Claude) involvement. This folder holds two games.

| Folder | AI involvement | Description |
|---|---|---|
| `game-1-solo` | Minimal — hand-built, Claude only answers direct questions | |
| `game-3-ai-assisted` | Full — Claude leads architecture, implementation, and polish | |

## Structure

Each `game-*` folder is fully self-contained — its own dependencies (venv / package.json), own tech stack, own assets — so a choice in one game (e.g. Flask + folium) doesn't constrain another (e.g. plain JS + Leaflet, or Phaser).

See the root `CLAUDE.md` for shared conventions, and each game folder's own `CLAUDE.md` for its specific brief and how involved Claude should be there.

## Running a game

Each game folder will have its own setup instructions once built (e.g. `python -m venv venv`, `pip install -r requirements.txt`, `flask run`), since stacks may differ per game.

# RUNNING SETUP:
backend/: uvicorn main:app --reload
hub/: streamlit run simple_hub.py (and login.py)
