# Bamberg Heritage Minigames

Three games, plus a shared backend:

```
mingame_ai/        Minesweeper on Bamberg GIS roofs
minigame_raw/      Chronological monument ranking
minigame_hybrid/   Spot the false sentence on a Bamberg block
backend/           GIS engine, GeoJSON, census data, combined launcher
```

## Run

From this folder, with the virtualenv active:

```bash
streamlit run backend/app.py              # all three games
streamlit run mingame_ai/main.py          # Monument Sweeper only
streamlit run minigame_raw/main.py        # Rank It only
streamlit run minigame_hybrid/main.py     # Block Lie only
```

Optional Carto key for the Sweeper map: copy `backend/.streamlit/secrets.toml.example` to `backend/.streamlit/secrets.toml` (and the same file under `mingame_ai/.streamlit/` if you start that game alone).
