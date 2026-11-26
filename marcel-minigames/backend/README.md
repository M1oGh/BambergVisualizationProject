# Backend

Shared GIS engine, GeoJSON, and the combined Streamlit launcher.

```bash
streamlit run backend/app.py
```

| Path | Role |
|------|------|
| `app.py` | Both games in one sidebar |
| `gis_engine.py` | Buildings, monuments, templates, click lookup |
| `theme.py` | Bamberg eggshell CSS |
| `data/` | `buildings.geojson`, `monuments.geojson` |
| `Datasets/` | Census and heritage source tables |
| `images/` | Source photos |
