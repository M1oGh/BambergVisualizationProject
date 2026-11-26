# Bamberg Heritage Minigames — Dokumentation

Start (aus dem Projektordner, venv aktiv):

```bash
streamlit run backend/app.py                 # beide Spiele
streamlit run mingame_ai/main.py            # nur Monument Sweeper
streamlit run minigame_raw/main.py           # nur Rank It
```

Ordner: `mingame_ai/`, `minigame_raw/`, `backend/` (GIS, Daten, Theme, kombinierter Launcher).

Diese Datei erklärt Architektur, Dateien, Funktionen, Datenflüsse und Spielregeln. Die laufende App enthält **Monument Sweeper** und **Rank It**. **Landlord or Tenant** ist aus dem Code entfernt; der zweite Teil dokumentiert die Implementierung vollständig, weil die Dateien und Funktionen so gebaut waren.

---

## Gemeinsame Hülle

### `main.py`

Einstiegspunkt. Setzt `page_title`, Wide-Layout, dunkles CSS (IBM Plex, Neon `#00ff00`, Rot `#ff2244`, Gelb `#ffd60a`) und die Sidebar mit Radio **Monument Sweeper** / **Rank It**. Je nach Auswahl ruft es `monument_sweeper.render()` oder `rank_it.render()` auf. CSS-Klassen für HUD, Zone-Card, Difficulty-Karten, Joker-Dialog und Folium-iframes leben hier, nicht in den Spielmodulen.

### `components/difficulty.py`

Gemeinsamer Schwierigkeitswähler für Lobby und Badges.

| Symbol | Rolle |
|--------|--------|
| `BAR_COUNTS` | Easy 1 Balken, Medium 2, Hard 3 |
| `ACCENTS` | CSS-Klasse `easy` / `medium` / `hard` |
| `bars_html(level, mini=False)` | HTML für die drei Balken |
| `badge_html(level, extra="")` | Kleines Badge z. B. `EASY` plus optionale Zusatzzeile |
| `render_picker(state_key, default="Medium")` | Drei Karten mit Buttons; speichert die Wahl in `st.session_state[state_key]` und gibt den Namen zurück |

### `components/__init__.py`, `utils/__init__.py`

Leere Paketmarker.

---

# Teil A — Monument Sweeper

## Spielidee

Minesweeper über echten Gebäudegrundrissen der Bamberger Inselstadt (Lange Straße / Grüner Markt). Der Spieler setzt Solaranlagen auf Dächer. Geschützte Denkmäler (BLfD / OSM-Heritage / Schnitt mit `monuments.geojson`) sind versteckt. Ein Treffer kostet ein Leben. Sichere Dächer zählen zur Quote und zeigen, wie viele Denkmal-Gebäude in **15 m** liegen (0 grün, 1–2 gelb, sonst rot). Ziel: Quote erreichen, bevor die Leben leer sind.

Schwierigkeit wird **vor** der Session gewählt. **New session** geht zurück in die Lobby.

| Stufe | Leben | Quote | Clustergröße | Denkmalanteil |
|-------|-------|-------|--------------|---------------|
| Easy | 5 | 10 | 32 to 42 | 12 to 16% |
| Medium | 3 | 15 | 40 to 60 | 20 to 25% |
| Hard | 2 | 18 | 50 to 70 | 30 to 36% |

Joker: mindestens 2 Leben, bestätigt im Dialog, markiert das ungenutzte sichere Dach mit der niedrigsten Nachbarzahl, zählt +1 Quote, kostet 1 Leben.

Karten: Play-Map **Carto Dark Matter** (Zoom-Boden 18, Viewport gelockt). Locator links **Carto Voyager** mit grünem Rechteck der Zone. Carto-Key aus `.streamlit/secrets.toml` (`CARTO_API_KEY`) oder Umgebung.

## Daten

| Datei | Inhalt |
|-------|--------|
| `data/buildings.geojson` | OSM-Gebäudegrundrisse (Rohdaten) |
| `data/monuments.geojson` | Denkmal-Polygone |
| `data/buildings_prepared.geojson` | Cache nach Clip, Flags und 15 m-Zählung (gitignored, wird neu gebaut) |

Koordinaten: Speichern und Karte in **EPSG:4326**. Meter-Rechnungen in **EPSG:25832** (UTM 32N). Historic Core:

```
lon 10.8855 to 10.8905, lat 49.8905 to 49.8940
```

## Datenfluss

```
buildings.geojson + monuments.geojson
        |
        v
prepare_buildings()  ->  Clip, is_monument, nearby_monuments_count, Cache
        |
        v
sample_round_cluster()  ->  kompaktes Cluster je Difficulty
        |
        v
Folium-Karte  ->  Klick  ->  find_building_at_point()  ->  _handle_click()
```

---

## `utils/gis_engine.py`

GIS-Backend nur für Monument Sweeper. Keine UI.

### Konstanten

| Name | Bedeutung |
|------|-----------|
| `ROOT`, `DATA_DIR` | Projektwurzel und `data/` |
| `BUILDINGS_PATH`, `MONUMENTS_PATH` | Roh-GeoJSON |
| `CACHE_PATH` | `buildings_prepared.geojson` |
| `METRIC_CRS` | `EPSG:25832` |
| `GEOGRAPHIC_CRS` | `EPSG:4326` |
| `HISTORIC_CORE_BBOX` | Rechteck Lange Straße / Grüner Markt |
| `NEARBY_BUFFER_METERS` | 15.0 |
| `SIMPLIFY_TOLERANCE_METERS` | 1.0, vereinfacht Polygone für die Karte |
| `CLUSTER_SIZE_RANGE` | Default (40, 60), von Difficulty überschrieben |
| `MONUMENT_RATE_RANGE` | Default (0.20, 0.25) |

### `_ensure_crs(gdf, crs=GEOGRAPHIC_CRS)`

Setzt CRS, falls keins da ist, sonst `to_crs`. Verhindert stille WGS84/UTM-Mischungen.

### `_clip_to_historic_core(buildings)`

Baut ein Shapely-`box` aus `HISTORIC_CORE_BBOX`, overlay `intersection`, behält Flächen. Gebäude außerhalb der Inselstadt-Spielzone fallen weg.

### `_heritage_mask(gdf)`

Bool-Serie: `True`, wenn OSM-Attribute Schutz anzeigen:

- `ref:BLfD` gesetzt und nicht leer
- `heritage` gesetzt und nicht leer
- `heritage:operator` enthält `blfd`

Das sind echte Felder, keine Zufallsminen.

### `_count_nearby_monument_buildings(buildings_m, buffer_m)`

Erwartet metrisches CRS. Für jedes **nicht**-Denkmal-Gebäude: 15 m-Puffer, Spatial Join mit Denkmal-Gebäuden, Anzahl eindeutiger Nachbarn (ohne Selbsttreffer). Denkmalzeilen bleiben 0. Das ist die Minesweeper-Zahl auf dem Dach.

### `prepare_buildings(buildings_path, monuments_path, force=False)`

Baut den Historic-Core-Pool:

1. Cache lesen, falls vorhanden und `force` falsch
2. Beide GeoJSON laden, CRS sichern, leere Geometrien droppen, `buffer(0)` gegen ungültige Polygone
3. Clip auf Historic Core
4. `building_id` als laufender Index
5. Nach UTM: `sjoin` Gebäude ∩ Denkmal-Polygone
6. Union mit `_heritage_mask` → Spalte `is_monument`
7. `nearby_monuments_count` über 15 m
8. Geometrie vereinfachen, zurück nach WGS84
9. Spalten: `building_id`, optional `name`, `is_monument`, `nearby_monuments_count`, `geometry`
10. Cache schreiben

### `sample_round_cluster(pool, rng, size_range, rate_range)`

Zieht ein räumlich kompaktes Cluster:

1. Zufällige Zielgröße und Denkmalquote in den Ranges
2. Seed: zufälliges Denkmal-Gebäude
3. Nächste Denkmäler und nächste sichere Gebäude nach Zentroid-Distanz (UTM)
4. `nearby_monuments_count` **im Cluster neu rechnen** (Nachbarschaft gilt nur innerhalb der Runde)

So bleibt die Zone ein Häuserblock, kein stadtweites Zufallssample.

### `map_center(gdf)`

Mittelpunkt der Bounding Box als `(lat, lon)` für Folium.

### `find_building_at_point(gdf, lat, lon)`

Klickauswertung:

1. Punkt-in-Polygon (`within`) in WGS84
2. Falls leer: nächstes Gebäude in UTM mit `max_distance=3` Meter (Klick knapp neben dem Polygon)
3. Sonst leeres GeoDataFrame

---

## `components/monument_sweeper.py`

UI und Spielzustand. Session-Keys beginnen mit `ms_`.

### Konstanten und Hilfen

| Name | Rolle |
|------|--------|
| `DIFFICULTIES` | lives, quota, size_range, rate_range, blurb |
| `NEON_GREEN`, `DANGER_RED`, `YELLOW`, `DEFAULT_FILL`, `DEFAULT_EDGE` | Dachfarben |
| `_STREET_ANCHORS` | 8 benannte Punkte im Kern für die Zonenkarte |
| `_MIN_ZOOM_FLOOR` / `_MAX_ZOOM` | 18 / 20 |
| `_BAMBERG_OVERVIEW` | Locator-Zentrum |

### `_nearest_street(lat, lon)`

Nächster Anker nach quadrierter Distanz. Liefert den Straßennamen für die Zone-Card (z. B. Lange Straße).

### `_zone_context(gdf)`

`district` immer `Inselstadt`, `street` über `_nearest_street` am Clusterzentrum, `landmark` nächstes benanntes Gebäude falls `name` existiert.

### `_ico(kind, color, size)`

Inline-SVG ohne Emoji: `pin`, `home`, `landmark`, `hint`, `heart`.

### `_FitAndLockViewport` (Folium `MacroElement`)

Nach `fitBounds` (Padding 8 px): Zoom mindestens 18, `setMinZoom`, `setMaxBounds` mit Viscosity 1. Verhindert Wegpannen nach Erlangen und hält Dächer klickbar groß.

### `_padded_max_bounds(gdf)`

Etwas größere Box um das Cluster (8 % oder mindestens 0.00012°) für Folium `max_bounds`.

### `_cfg()`

Aktuelles `DIFFICULTIES[ms_difficulty]`, Fallback Medium.

### `_init_state()`

Legt Session-Defaults an, ohne vorhandene Werte zu überschreiben:

`ms_quota`, `ms_lives`, `ms_revealed` (dict `building_id → "safe"|"monument"`), `ms_message`, `ms_game_over`, `ms_won`, `ms_last_click`, `ms_round_id`, `ms_cluster`, `ms_playing`, `ms_difficulty`.

### `_deal_new_zone(pool)`

`sample_round_cluster` mit Difficulty-Ranges, Quota/Leben zurücksetzen, `ms_playing=True`, `ms_round_id` hochzählen (invalidiert Folium-Widget-Keys).

### `reset_game()`

`ms_playing=False`, Cluster weg. Lobby.

### `_count_color(n)`

0 neon, 1–2 gelb, sonst rot. Für die Nachbarzahl im Toast.

### `_style_function(feature)`

GeoJSON-Stil: unberührt grau, safe neon, monument rot. Liest `ms_revealed`.

### `_carto_api_key()` / `_carto_tiles(style)` / `_dark_tile_layer()`

Key aus Secrets oder Env. Dark Matter oder Voyager-URL, optional `?key=`.

### `_build_map(gdf, place)`

Dunkle Play-Map, Gebäude als GeoJSON, Tooltip `Roof #`, Viewport-Lock.

### `_build_locator_map(gdf, place)`

Kleine Voyager-Karte, nicht interaktiv, grünes gefülltes Rechteck der Cluster-Bounds. Kein Kreis, keine Legend.

### `_handle_click(gdf, lat, lon)`

Ignoriert Klicks nach Win/Lose. Dedupliziert denselben Klick über `ms_last_click`. Dann:

- kein Gebäude → Info-Toast
- schon aufgedeckt → Info
- `is_monument` → rot, −1 Leben, DENIED, bei 0 Leben Game Over
- sonst safe, +1 Quota, Nachbarzahl, bei Quota Win

### `give_hint()`

Joker-Logik: braucht ≥2 Leben, wählt unaufgedecktes sicheres Dach mit kleinstem `nearby_monuments_count`.

### `_hint_confirm_dialog()`

`@st.dialog("Joker")`: Confirm ruft `give_hint()`, Cancel schließt.

### `_hearts(lives, max_lives)`

SVG-Herzen, gefüllt vs. grau.

### `_load_core_pool()`

`@st.cache_resource` um `prepare_buildings()`. Einmal pro Prozess.

### `_render_lobby(pool)`

Titel, `render_picker("ms_diff_widget")`, Blurb, **Start session** → `_deal_new_zone`.

### `render()`

Öffentliche API. Lobby oder Split: links HUD (Quota-Progress, Leben, Zone-Card, Locator, Joker, Toasts, New session), rechts Play-Map. `st_folium` gibt `last_clicked`; bei Zustandsänderung `st.rerun()`, damit Dachfarben neu zeichnen. Map-Key enthält `ms_round_id` und `len(ms_revealed)`.

---

# Teil B — Landlord or Tenant (entfernt)

Das Spiel ist nicht mehr in der App. So war es gebaut.

## Spielidee

Stadtweite **100 m-Zensuszellen** (Zensus 2022). Der Spieler sieht Carto Voyager (Dächer/Straßen), schätzt die **Eigentümerquote** (Anteil bewohnter Wohnungen, die den Bewohnern gehören) per Schieber 0 to 100, **Lock in**. Danach: wahrer Wert, Zahlengerade Guess vs. Zensus, Balken Detached / Two family / Apartment. EFH-Zellen lagen im Mittel bei ca. 82 % Eigentum, MFH bei ca. 33 %. Die Lektion sind Ausreißer (Eigentumswohnungen im Geschossbau).

Kein Lives-Sweeper, sondern Runden plus Punktzahl.

| Stufe | Runden | Volle Punkte bis Fehler | Null bei | Joker |
|-------|--------|-------------------------|----------|--------|
| Easy | 5 | 8 Prozentpunkte | 30 | nein; klare EFH-hoch oder MFH-niedrig, keine KLAMMERN |
| Medium | 6 | 5 | 20 | ja, Mix vorher |
| Hard | 8 | 3 | 12 | ja; Mischband 40 to 60 oder Residual |

Score linear dazwischen, ganzzahlig 0 to 100. Joker: Mix vor dem Tipp, Rundenscore × 0.7, einmal pro Runde, nicht in Easy. `KLAMMERN` (Destatis unsicher) erst nach Reveal als `Census estimate`.

Daten: deutschlandweite CSVs, Clip Bamberg in EPSG:3035 (E ca. 4.381e6 to 4.389e6, N 2.971e6 to 2.982e6), Join auf `GITTER_ID_100m`, Cache `data/bamberg_landlord.parquet` (ca. 1577 spielbare Zellen). `–` war fehlend, nicht 0.

## Entfernte Dateien

| Datei | Rolle |
|-------|--------|
| `components/landlord_or_tenant.py` | UI, Slider, Scoring, Karten |
| `utils/zensus_grid.py` | CSV-Clip, Join, Quadrate, Sampling |
| `data/bamberg_landlord.parquet` | Cache |

Zusätzlich in `main.py`: Radio-Eintrag, `.lt-*` CSS, Joker-Keys `lt_hint_*`. Abhängigkeit `pyarrow` nur für Parquet.

---

## `utils/zensus_grid.py` (war)

### Konstanten

`QUOTE_CSV` Eigentümerquote 100 m, `TYPE_CSV` Wohnungen nach Gebäudetyp. `GRID_CRS` EPSG:3035, Zellenkante 100 m über Mittelpunkt ± 50 m. `EFH_COLS` / `ZFH_COLS` / `MFH_COLS` Destatis-Spalten.

### `parse_census_number(value)`

Deutsches Komma, Gedankenstrich und `–` → `None` (nicht 0).

### `_read_clipped_csv(path, columns)`

Semikolon, alles String, Filter Bamberg-BBox über `x_mp_100m` / `y_mp_100m`.

### `_sum_counts(frame, columns)`

Summiert Typ-Spalten, Lücken als 0 nur **innerhalb** der Summe, nicht für die Quote.

### `build_bamberg_landlord_grid(force=False)`

1. Parquet lesen oder CSVs clippen
2. Quote parsen, Zeilen ohne Zahl droppen, Flag `klammern`
3. Typologie zählen, Join inner auf Gitter-ID
4. `efh_share` / `zfh_share` / `mfh_share` gegen `Insgesamt_Wohnungen`
5. `dominant`: Anteil ≥ 0.55 sonst `mixed`
6. Quadrate in 3035, nach 4326, Parquet schreiben

### `pool_for_difficulty(gdf, difficulty)`

Mindestens 10 Wohnungen. Easy: keine KLAMMERN und (EFH+Quote≥70 oder MFH+Quote≤40). Hard: Quote 40 to 60 oder Residual. Sonst Medium-Pool. Zu dünn: Fallback Medium.

### `sample_session_cells(gdf, difficulty, n, rng)`

`n` eindeutige `cell_id` ohne Zurücklegen.

### `cell_row(gdf, cell_id)`

Eine Zeile oder `KeyError`.

---

## `components/landlord_or_tenant.py` (war)

Session-Keys `lt_*`. Voyager für Play **und** Locator. Play-Zoom-Boden 17. Ungelöste Zelle grau/transparent, nach Reveal neon / gelb / rot je nach Rundenscore. Locator-Rechteck immer grün.

### `round_score(guess, truth, full_at, zero_at, joker)`

`error = |guess − truth|`. ≤ `full_at` → 100, ≥ `zero_at` → 0, dazwischen linear. Bei Joker × 0.7.

### `_score_color(score)`

None grau, ≥70 neon, ≥40 gelb, sonst rot.

### `_cell_bounds` / `_cell_center`

Folium-Bounds und Zentrum aus der Zellgeometrie.

### `_init_state` / `_start_session` / `end_session`

Session anlegen, `n` Zellen ziehen, Lobby zurück.

### `_lock_in()`

Score berechnen, an `lt_round_scores` anhängen, `lt_revealed=True`.

### `_next_round()`

Nächste Zelle oder `lt_session_over` (Recap).

### `_build_play_map(row, score)` / `_build_locator_map(row)`

Voyager, Rechteck, Viewport-Lock bzw. Stadtübersicht mit FitBounds auf Bamberg.

### `_html` / `_typology_bar` / `_number_line`

HTML ohne Markdown-Einrückungsfallen; Stapelbalken; Marker Guess (gelb) vs. Census (neon).

### `_joker_dialog()`

Bestätigt Mix-Reveal und 30 %-Kosten.

### `_load_pool()`

`@st.cache_resource` → `build_bamberg_landlord_grid()`.

### `_render_lobby` / `_render_recap` / `render`

Lobby mit Picker; Recap Summe und Zeilen Guess/Census/Punkte; Play: links Round/Score/Zone/Locator/Joker/Slider oder Reveal, rechts Karte. **New session** → `end_session`.

---

# Rank It

Chronologie-Minispiel: fünf zufällige Bamberger Denkmäler von ältestem zu neuestem sortieren. Keine Schwierigkeitsstufen, kein Drag-and-Drop. Beim Öffnen startet sofort eine Runde. **Up** / **Down** tauschen zwei Nachbarn. **Submit** färbt richtige Plätze neon und zeigt das Jahr, falsche rot. **New round** zieht fünf neue.

Der Code steckt in einer Datei und nutzt nur normales Streamlit (`st.image`, `st.button`).

## Dateien

| Datei | Rolle |
|-------|--------|
| `components/rank_it.py` | Pool, Runde, Liste, Check, UI |
| `assets/*.jpg` | Bilder neben den Namen |
| `main.py` | Ruft `rank_it.render()` auf; CSS `.rank-pole` |

## Spielablauf

```
render()
  erster Besuch: start_round()  ->  5 Denkmäler, gemischt
        |
        v
  Up / Down tauschen Einträge in rank_list
        |
        v
  Submit setzt rank_checked
        |
        v
  Vergleich mit sorted(..., key=year)
```

Platz i ist richtig, wenn dort dasselbe `id` steht wie in der nach Jahr sortierten Liste.

## `components/rank_it.py`

| Symbol | Rolle |
|--------|--------|
| `MONUMENTS` | 10 Denkmäler: `id`, `name`, `year`, `image` |
| `start_round()` | 5 zufällige, gemischt; `rank_checked=False` |
| `render()` | Zeilen mit Bild, Name, Up, Down; Submit; New round; Toast |

Session: `rank_list` ist die aktuelle Reihenfolge (die Original-Dicts aus `MONUMENTS`, nicht kopiert mit Extra-Feldern). `rank_checked` sperrt Up/Down nach Submit.

Richtige Zeile: Name neon, Caption = Jahr. Falsche Zeile: Name rot, Caption `wrong position`. Vorher: `year ????`.

## Monument-Pool

| id | Name | Jahr |
|----|------|------|
| `dom` | Bamberger Dom | 1012 |
| `michael` | Kloster St. Michael | 1015 |
| `altenburg` | Altenburg | 1109 |
| `obere_pfarre` | Obere Pfarre | 1338 |
| `rathaus` | Altes Rathaus | 1387 |
| `hofhaltung` | Alte Hofhaltung | 1568 |
| `geyerswoerth` | Schloss Geyerswörth | 1580 |
| `residenz` | Neue Residenz | 1601 |
| `boettingerhaus` | Böttingerhaus | 1707 |
| `concordia` | Villa Concordia | 1716 |

---

## Abhängigkeiten (`requirements.txt`)

`streamlit`, `streamlit-folium`, `folium`, `geopandas`, `shapely`, `pyproj`, `pandas`, `Pillow`.
