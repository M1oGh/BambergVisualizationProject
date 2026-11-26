import streamlit as st
import folium
import geopandas as gpd
import altair as alt
import pandas as pd
from numpy.random import default_rng as rng
from branca.element import MacroElement, Template
from streamlit_folium import st_folium
import random
from plotly.subplots import make_subplots
import csv

# Start with Rent, then cycle through the attributes
if "attribute_index" not in st.session_state:
    st.session_state.attribute_index = 0

if "guesses" not in st.session_state:
    st.session_state.guesses = []

if "start" not in st.session_state:
    st.session_state.start = []

if "buttontext" not in st.session_state:
    st.session_state.buttontext = "Start"

if "correct" not in st.session_state:
    st.session_state.correct = 2

if "score" not in st.session_state:
    st.session_state.score = 0

if "data" not in st.session_state:
    datat = []
    with open("data.csv") as csvfile:
        reader = csv.reader(csvfile)
        for row in reader:
            datat.append(row)

    for i in range(len(datat)):
        if i > 0:
            for j in range(len(datat[1])):
                datat[i][j] = float(datat[i][j])
    st.session_state.data = datat

# --- Page configuration ---
st.set_page_config(
    page_title="Higher or Lower",
    page_icon="🗺️",
    layout="wide"
)

# --- Custom styling ---
st.markdown("""
<style>
/* Overall page */
.stApp {
    background-color: #F5F7FB;
    color: #18243A;
}

.block-container {
    max-width: 1150px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

/* Main title */
h1 {
    color: #18243A;
    font-size: 2.4rem !important;
    font-weight: 750 !important;
    letter-spacing: -0.06rem;
}

/* Supporting text */
.subtitle {
    color: #66748B;
    font-size: 1rem;
    margin-top: -0.6rem;
    margin-bottom: 1.5rem;
}

/* Question panel */
.question-card {
    background: #FFFFFF;
    border: 1px solid #E1E7F0;
    border-left: 5px solid #3974E8;
    border-radius: 12px;
    padding: 1rem 1.25rem;
    margin: 1rem 0 1.25rem 0;
    box-shadow: 0 2px 8px rgba(24, 36, 58, 0.04);
}

.question-label {
    color: #66748B;
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 0.25rem;
}

.question-text {
    color: #18243A;
    font-size: 1.3rem;
    font-weight: 650;
}

/* Buttons */
.stButton > button {
    height: 76px;
    width: 100%;
    box-sizing: border-box;

    border-radius: 10px;
    border: none;
    background-color: #3974E8;
    color: white;

    font-weight: 650;
    font-size: 1rem;
    transition: background-color 0.15s ease;
}

.stButton > button:hover {
    background-color: #285CC0;
    color: white;
    border: none;
}

/* Score card matches the button */
.score-card {
    height: 76px;
    box-sizing: border-box;

    background: #FFFFFF;
    border: 1px solid #E1E7F0;
    border-radius: 10px;
    padding: 0.5rem 1rem;

    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;

    text-align: center;
}

.score-label {
    color: #66748B;
    font-size: 0.8rem;
    font-weight: 600;
}

.score-value {
    color: #3974E8;
    font-size: 1.45rem;
    font-weight: 750;
}

.stApp {
    height: 100dvh;
    overflow: hidden;
}

/* Map frame */
div[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 12px;
}

/* Hide the top toolbar
[data-testid="stToolbar"] {
    visibility: hidden;
    height: 0%;
    position: fixed;
}
*/

/* Remove the header space */
[data-testid="stHeader"] {
    background: rgba(0, 0, 0, 0);
}

/* Hide the Deploy button */
.stDeployButton {
    display: none;
}

/* Game heading and instructions */
.guess-subtitle {
    color: #66748B;
    font-size: 0.95rem;
    margin-top: -0.5rem;
    margin-bottom: 1.2rem;
}

/* Main game card */
.guess-game-card {
    background: white;
    border: 1px solid #E1E8F2;
    border-radius: 16px;
    padding: 1.2rem;
    margin-bottom: 1rem;
    box-shadow: 0 4px 16px rgba(24, 36, 58, 0.04);
}

/* Attribute headings */
.guess-attribute {
    color: #66748B;
    font-size: 0.78rem;
    font-weight: 700;
    text-align: center;
    min-height: 2.5rem;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0.25rem;
}

/* Individual guess tiles */
.guess-tile {
    border-radius: 10px;
    padding: 0.7rem 0.15rem;
    margin: 0.25rem 0;
    text-align: center;
    font-weight: 700;
    font-size: 0.95rem;
    border: 1px solid #E1E8F2;
    min-height: 2.8rem;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.2rem;
    overflow-wrap: anywhere;
}

.guess-tile-high {
    background: #FFF0F0;
    color: #B42332;
    border-color: #F5C7CB;
}

.guess-tile-low {
    background: #FFF4E5;
    color: #9A5700;
    border-color: #F1D5A8;
}

.guess-tile-correct {
    background: #E7F7EF;
    color: #18794E;
    border-color: #B8E5CD;
}

/* Guess count */
.guess-count {
    color: #66748B;
    font-size: 0.85rem;
    margin-bottom: 0.5rem;
}

/* Success and failure banners */
.guess-win {
    background: #E7F7EF;
    color: #18794E;
    border: 1px solid #B8E5CD;
    border-radius: 12px;
    padding: 0.9rem 1rem;
    font-weight: 600;
    margin-top: 1rem;
}

.guess-miss {
    background: #FFF0F0;
    color: #B42332;
    border: 1px solid #F5C7CB;
    border-radius: 12px;
    padding: 0.9rem 1rem;
    font-weight: 600;
    margin-top: 1rem;
}

.overlay-tile {
    min-width: 65px;
    padding: 5px 7px;
    border-radius: 6px;
    text-align: center;
    font-weight: 600;
    font-size: 12px;
    border: 1px solid transparent;
    box-sizing: border-box;
}

.overlay-tile.correct {
    background-color: #D1FAE5;
    color: #047857;
    border-color: #A7F3D0;
}

.overlay-tile.high {
    background-color: #FEE2E2;
    color: #B91C1C;
    border-color: #FECACA;
}

.overlay-tile.low {
    background-color: #DBEAFE;
    color: #1D4ED8;
    border-color: #BFDBFE;
}

.header-container {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0px 0px;
        margin-bottom: 0px;
    }

    .header-title {
        font-size: 26px;
        font-weight: 1000;
        margin: 0;
    }

    .hub-button {
        background-color: #262730;
        color: white !important;
        padding: 9px 18px;
        border-radius: 6px;
        text-decoration: none !important;
        font-size: 14px;
        font-weight: 500;
    }

    .hub-button:hover {
        background-color: #41424c;
    }

</style>
""", unsafe_allow_html=True)

st.markdown(f"""
    <div class="header-container">
         <h1 class="header-title">Which is Higher</h1>
        <a href="http://127.0.0.1:8501/?sid={st.query_params.get('sid', '')}"
           target="_self"
           class="hub-button">
            Hub
        </a>
    </div>
""", unsafe_allow_html=True)

tab3, tab4 = st.tabs(["Play", "Results"])

with tab3:

    areas = gpd.read_file("city_areas.geojson").to_crs("EPSG:4326")

    attributes = [
        "Rent (€)",
        "Bike Quality",
        "Bus Connection"
    ]

    data = []
    with open("data.csv") as csvfile:
        reader = csv.reader(csvfile)
        for row in reader:
            data.append(row)

    for i in range(len(data)):
        if i > 0:
            for j in range(len(data[1])):
                data[i][j] = float(data[i][j])

    info = ["Base rent per m² acording to the 2022 census: ergebnisse.zensus2022.de",
            "Based on the cycling quality index by osm-verkehrswende.org.\n A combination of OSM data including type of cycle path, pavement, traffic situation, and more",
            "A comination of amount of stops per km², bus frequency, and amount of bus lines on a weekday.\n Based on public data provided by VGN: vgn.de/web-entwickler/open-data/",
            "Amount of restaurants in the area based on OSM data(could have missing entries)",
            "Amount of Grocery Stores in the area based on OSM data(could have missing entries)"]

    current_attribute = attributes[st.session_state.attribute_index]

    st.markdown(
        f"""
        <div class="question-card">
            <div class="question-text"
                title="{info[st.session_state.attribute_index]}">
                Which area has higher {current_attribute.lower()}? 🛈
            </div>
            <div style="color:#66748B; margin-top:0.4rem; font-size:0.9rem;">
                Click one of the highlighted areas on the map.
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    m2 = folium.Map(
        location=[49.896, 10.920],
        zoom_start=12.3
    )

    geojson = folium.GeoJson(
        areas.to_json(),

        style_function=lambda feature: {
            "fillColor": "gray",
            "color": "black",
            "weight": 2,
            "fillOpacity": 0.5,
        },

        tooltip=folium.GeoJsonTooltip(
            fields=["name"],
            aliases=[""]
        )
    )

    geojson.add_to(m2)

    class ClickColor2(MacroElement):

        def __init__(self, geojson, start, attribute):
            super().__init__()

            self.geojson = geojson
            self.start = start
            self.attribute = attribute

            self._template = Template("""
            {% macro script(this, kwargs) %}

            var geojsonLayer = {{ this.geojson.get_name() }};

            var hoveredTooltip = null;

            geojsonLayer.eachLayer(function(layer) {

                areas = {{ this.start }};
                correct = 2;
                guessed = 0;
                //data = {{ this.data }};

                if (layer.feature.properties.id == areas[0][0] || layer.feature.properties.id == areas[1][0]) {

                    layer.setStyle({
                        fillColor: 'blue',
                        fillOpacity: 0.5,
                        color: 'black',
                        weight: 2
                    });

                }
                layer.on('click', function(e) {
                    if (guessed == 0) {
                        correct = 2;
                        if (layer.feature.properties.id == areas[0][0]) {
                            if (areas[0][1]>=areas[1][1]) {
                                layer.setStyle({
                                fillColor: 'green',
                                    fillOpacity: 0.5,
                                    color: 'black',
                                    weight: 2
                                });
                                correct = 1;
                            }
                            if (areas[0][1]<areas[1][1]) {
                                layer.setStyle({
                                    fillColor: 'red',
                                    fillOpacity: 0.5,
                                    color: 'black',
                                    weight: 2
                                });
                                correct = 0;
                            }
                            if (guessed == 0) {
                                layer.feature.properties.statevar = correct;
                                guessed = 1;
                                geojsonLayer.eachLayer(function(areaLayer) {

    var areaId = areaLayer.feature.properties.id;
    var value;
    var areaName = areaLayer.feature.properties.name;

    if (areaId == areas[0][0]) {
        value = areas[0][1];
    } else if (areaId == areas[1][0]) {
        value = areas[1][1];
    } else {
        return;
    }

    areaLayer.bindTooltip(
        "{{ this.attribute }}" + ": " + value,
        {
            permanent: true,
            direction: "top",
            sticky: false,
            opacity: 0.95,
            className: "game-value-tooltip"
        }
    ).openTooltip();
   areaLayer.on('mouseover', function(e) {
    var layer = e.target;
    layer.bringToFront();

    // Reset the previously hovered tooltip
    if (hoveredTooltip) {
        hoveredTooltip.style.zIndex = 1;
    }

    // Raise the tooltip for the area under the mouse
    var tooltip = layer.getTooltip();

    if (tooltip && tooltip.getElement()) {
        hoveredTooltip = tooltip.getElement();
        hoveredTooltip.style.zIndex = 10000;
    }

    layer.openTooltip();
});
});
                            }
                        }

                        if (layer.feature.properties.id == areas[1][0]) {
                            if (areas[1][1]>=areas[0][1]) {
                                layer.setStyle({
                                fillColor: 'green',
                                    fillOpacity: 0.5,
                                    color: 'black',
                                    weight: 2
                                });
                                correct = 1;
                            }
                            if (areas[1][1]<areas[0][1]) {
                                layer.setStyle({
                                    fillColor: 'red',
                                    fillOpacity: 0.5,
                                    color: 'black',
                                    weight: 2
                                });
                                correct = 0;
                            }
                            if (guessed == 0) {
                                layer.feature.properties.statevar = correct;
                                guessed = 1;
                                geojsonLayer.eachLayer(function(areaLayer) {

    var areaId = areaLayer.feature.properties.id;
    var value;
    var areaName = areaLayer.feature.properties.name;

    if (areaId == areas[0][0]) {
        value = areas[0][1];
    } else if (areaId == areas[1][0]) {
        value = areas[1][1];
    } else {
        return;
    }

    areaLayer.bindTooltip(
        "{{ this.attribute }}" + ": " + value,
        {
            permanent: true,
            direction: "top",
            sticky: false,
            opacity: 0.95,
            className: "game-value-tooltip"
        }
    ).openTooltip();
    areaLayer.on('mouseover', function(e) {
    var layer = e.target;
    layer.bringToFront();

    // Reset the previously hovered tooltip
    if (hoveredTooltip) {
        hoveredTooltip.style.zIndex = 1;
    }

    // Raise the tooltip for the area under the mouse
    var tooltip = layer.getTooltip();

    if (tooltip && tooltip.getElement()) {
        hoveredTooltip = tooltip.getElement();
        hoveredTooltip.style.zIndex = 10000;
    }

    layer.openTooltip();
});
});
                            }
                        }            
                    
                        layer._path.blur();
                
                        selected = layer;
                    }
                    layer.feature.properties.statevar = correct;
                });

            });

            {% endmacro %}
            """)


    ClickColor2(
        geojson,
        st.session_state.start,
        attributes[st.session_state.attribute_index]
    ).add_to(m2)

    with st.container(border=True):
        map_data = st_folium(
            m2,
            width='stretch',
            height=420
        )

    if map_data and map_data.get("last_active_drawing"):
        properties = map_data["last_active_drawing"]["properties"]

        st.session_state.correct = properties["statevar"]
        if st.session_state.correct == 1:
            st.session_state.buttontext = "Next"
        if st.session_state.correct == 0:
            st.session_state.buttontext = "Restart"


    st.markdown("<div style='height:0.5rem'></div>",
            unsafe_allow_html=True)

    col1, col2 = st.columns([2, 1], gap="medium")

    with col1:
        if st.button(
            st.session_state.buttontext,
            use_container_width=True
        ):
            st.session_state.start = [[0, 0], [0, 0]]
            st.session_state.start[0][0] = random.randint(1, 28)
            st.session_state.start[1][0] = random.randint(1, 28)

            while (
                st.session_state.start[0][0]
                == st.session_state.start[1][0]
            ):
                st.session_state.start[1][0] = random.randint(1, 28)

            # Move to the next attribute
            st.session_state.attribute_index = (
                st.session_state.attribute_index + 1
            ) % len(attributes)

            # Get values for the selected attribute
            attribute_index = st.session_state.attribute_index

            st.session_state.start[0][1] = (
                st.session_state.data[
                    st.session_state.start[0][0]
                ][attribute_index]
            )

            st.session_state.start[1][1] = (
                st.session_state.data[
                    st.session_state.start[1][0]
                ][attribute_index]
            )

            st.session_state.buttontext = "..."

            if st.session_state.correct == 1:
                st.session_state.score = st.session_state.score + 1

            if st.session_state.correct == 0:
                st.session_state.score = 0

            st.session_state.correct = 2
            st.rerun()
    with col2:
        st.markdown(
            f"""
            <div class="score-card">
                <div class="score-label">SCORE</div>
                <div class="score-value">
                    {st.session_state.score}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

with tab4:
    st.title("Results")

    areas = alt.topo_feature(
        "app/static/city_areas.topojson",
        "data"
    )

    data_cycle = pd.DataFrame({
    'name': ['Nonnengraben', 'Innenstadt', 'Wilhelmsplatz', 'Haingebiet', 'Luisenhain', 'Inselstadt Nord', 'Erba', 'Kirchberg', 'Stephansberg', 'Am Bruderwald', 'Babenberger Viertel', 'Berggebiet', 'Michelsberg', 'Gaustadt', 'Main-Donau-Kanal', 'Gereuth', 'Wunderburg', 'Gärtnerstadt', 'Friedhof', 'Hafen', 'Bamberg-Nord', 'Bamberg-Süd-Ost', 'Volkspark', 'Bamberg-Ost', 'Gewerbegebiet Fürstenwiesenweg', 'Am Börstig', 'Gartenstadt', 'Flugplatz'],
    'truerank': [19, 7, 5, 2, 15, 4, 9, 26, 6, 12, 13, 21, 22, 18, 20, 23, 8, 1, 16, 25, 17, 10, 14, 3, 11, 28, 24, 27],
    'percrank': [11, 8, 5, 4, 14, 7, 10, 24, 6, 17, 16, 27, 18, 20, 19, 25, 3, 1, 12, 23, 13, 21, 15, 2, 9, 22, 28, 26],
    'descrep': [8, -1, 0, -2, 1, -3, -1, 2, 0, -5, -3, -6, 4, -2, 1, -2, 5, 0, 4, 2, 4, -11, -1, 1, 2, 6, -4, 1]
    })

    average_rent = pd.DataFrame({
    'name': ['Nonnengraben', 'Innenstadt', 'Wilhelmsplatz', 'Haingebiet', 'Luisenhain', 'Inselstadt Nord', 'Erba', 'Kirchberg', 'Stephansberg', 'Am Bruderwald', 'Babenberger Viertel', 'Berggebiet', 'Michelsberg', 'Gaustadt', 'Main-Donau-Kanal', 'Gereuth', 'Wunderburg', 'Gärtnerstadt', 'Friedhof', 'Hafen', 'Bamberg-Nord', 'Bamberg-Süd-Ost', 'Volkspark', 'Bamberg-Ost', 'Gewerbegebiet Fürstenwiesenweg', 'Am Börstig', 'Gartenstadt', 'Flugplatz'],
    'truerank': [5, 3, 8, 11, 23, 6, 1, 13, 12, 16, 19, 10, 7, 21, 27, 26, 18, 4, 2, 9, 15, 24, 17, 20, 14, 28, 22, 25],
    'percrank': [2, 5, 4, 12, 24, 11, 1, 10, 19, 18, 14, 9, 6, 27, 26, 21, 16, 8, 3, 13, 17, 20, 23, 22, 7, 28, 15, 25],
    'descrep': [3, -2, 4, -1, -1, -5, 0, 3, -7, -2, 5, 1, 1, -6, 1, 5, 2, -4, -1, -4, -2, 4, -6, -2, 7, 0, 7, 0]
    })

    bus_connection_score = pd.DataFrame({
    'name': ['Nonnengraben', 'Innenstadt', 'Wilhelmsplatz', 'Haingebiet', 'Luisenhain', 'Inselstadt Nord', 'Erba', 'Kirchberg', 'Stephansberg', 'Am Bruderwald', 'Babenberger Viertel', 'Berggebiet', 'Michelsberg', 'Gaustadt', 'Main-Donau-Kanal', 'Gereuth', 'Wunderburg', 'Gärtnerstadt', 'Friedhof', 'Hafen', 'Bamberg-Nord', 'Bamberg-Süd-Ost', 'Volkspark', 'Bamberg-Ost', 'Gewerbegebiet Fürstenwiesenweg', 'Am Börstig', 'Gartenstadt', 'Flugplatz'],
    'truerank': [15, 1, 3, 19, 27, 6, 24, 4, 9, 20, 18, 11, 17, 7, 28, 23, 13, 2, 14, 25, 22, 8, 21, 5, 12, 26, 10, 16],
    'percrank': [17, 1, 7, 18, 16, 4, 21, 3, 6, 27, 20, 12, 14, 8, 28, 26, 15, 2, 19, 25, 23, 10, 22, 5, 9, 24, 11, 13],
    'descrep': [-2, 0, -4, 1, 11, 2, 3, 1, 3, -7, -2, -1, 3, -1, 0, -3, -2, 0, -5, 0, -1, -2, -1, 0, 3, 2, -1, 3]
    })


    datasets = {
        "Bike Quality": data_cycle,
        "Average Rent": average_rent,
        "Bus Connection Score": bus_connection_score
    }

    selected_dataset = st.selectbox(
        "Choose an Attribute",
        options=list(datasets.keys()),
            key="visualization_dataset"
    )

    # Use the selected dataset throughout the visualization
    data = datasets[selected_dataset]

    # ---------- Add underlying data ----------
    raw_data = pd.DataFrame(
        st.session_state.data[1:],
        columns=[
            "Rent",
            "Bike Quality",
            "Bus Connection",
            "Restaurants",
            "Grocery Stores"
        ]
    )

# Rename columns for easier use in Altair
    raw_data.columns = [
        "rent",
        "bike_quality",
        "bus_connection",
        "restaurants",
        "grocery_stores"
    ]

# Match the underlying values to the corresponding districts
    raw_data.insert(0, "name", data["name"].values)

# Merge underlying values with ranking data
    data = data.merge(raw_data, on="name", how="left")

# Map each selected dataset to its underlying data column
    tooltip_columns = {
        "Bike Quality": ("bike_quality", "Bike Quality", ".3f"),
        "Average Rent": ("rent", "Rent (€)", ".2f"),
        "Bus Connection Score": ("bus_connection", "Bus Connection", ".3f")
    }

    tooltip_column, tooltip_title, tooltip_format = tooltip_columns[selected_dataset]

    font = "Arial"
    navy = "#18243A"
    muted = "#66748B"
    border = "#D8E1EF"
    background_color = "#F5F7FB"
    blue = "#3974E8"

    background = alt.Chart(
        alt.Data(values=[{"url": "app/static/Karte.png"}])
    ).mark_image(
        width=400,
        height=400
    ).encode(
        url="url:N",
        x=alt.value(200),
        y=alt.value(200)
    )

    chart = (
        alt.Chart(areas)
        .mark_geoshape(
            fill="#E8EDF4",
            fillOpacity=0.8,
            stroke="#FFFFFF",
            strokeWidth=1
        )
        .encode(
            tooltip="properties.name:N"
        )
        .project(type="mercator")
        .properties(width=400, height=400)
    )

    highlight = alt.selection_point(
        fields=["name"],
        empty="all"
    )

    sort_order = alt.param(
        name="sort_order",
        value="True Ranking",
        bind=alt.binding_select(
            options=[
                "True Ranking",
                "Percieved Ranking",
                "Discrepancy"
            ],
            name="Sort by: "
        )
    )

    map_chart = (
        alt.Chart(areas)
        .transform_lookup(
            lookup="properties.name",
            from_=alt.LookupData(
                data=data,
                key="name",
                fields=["name", "truerank", "percrank", "descrep", "rent", "bike_quality", "bus_connection"]
            )
        )
        .transform_calculate(
            map_value="""
                sort_order == 'True Ranking' ? datum.truerank :
                sort_order == 'Percieved Ranking' ? datum.percrank :
                datum.descrep
            """
        )
        .mark_geoshape(
            stroke="#2C2C2C",
            strokeWidth=0.8,
            fillOpacity=0.7
        )
        .encode(
            color=alt.Color(
                "map_value:Q",
                scale=alt.Scale(
                    domain=alt.ExprRef(
                        expr="""
                            sort_order == 'True Ranking' ? [1, 28] :
                            sort_order == 'Percieved Ranking' ? [1, 28] :
                            [-10, 10]
                        """
                    ),
                    scheme=alt.ExprRef(
                        expr="""
                            sort_order == 'Discrepancy' ? 'redblue' : 'yellowgreen'
                        """
                    ),
                    reverse=True
                ),
                title="Ranking / discrepancy",
                legend=alt.Legend(
                    orient="bottom",
                    direction="horizontal",
                    gradientLength=220,
                    titleFont=font,
                    labelFont=font,
                    titleColor=navy,
                    labelColor=muted,
                    titleFontSize=11,
                    labelFontSize=10
                )
            ),
            opacity=alt.condition(
                highlight,
                alt.value(1),
                alt.value(0.7)
            ),
            strokeWidth=alt.condition(
                highlight,
                alt.value(2.5),
                alt.value(0.8)
            ),
            tooltip=[
                alt.Tooltip("properties.name:N", title="District"),
                alt.Tooltip("truerank:Q", title="True rank"),
                alt.Tooltip("percrank:Q", title="Perceived rank"),
                alt.Tooltip("descrep:Q", title="Discrepancy", format="+.0f"),
                alt.Tooltip(
                    f"{tooltip_column}:Q",
                    title=tooltip_title,
                    format=tooltip_format
                )
            ]
        )
        .add_params(highlight)
        .project(type="mercator")
        .properties(
            width=400,
            height=400,
            title=alt.Title(
                "Area distribution",
                subtitle="low rank = higher value",
                font=font,
                color=navy,
                fontSize=17,
                subtitleColor=muted,
                subtitleFontSize=11,
                anchor="start"
            )
        )
    )

    chart3 = (
        alt.Chart(data)
        .transform_calculate(
            sort_value="""
                sort_order == 'True Ranking' ? datum.truerank :
                sort_order == 'Percieved Ranking' ? datum.percrank :
                -datum.descrep
            """
        )
        .mark_bar(
            cornerRadiusEnd=3,
            height=13
        )
        .encode(
            y=alt.Y(
                "name:N",
                title=None,
                sort=alt.SortField(
                    field="sort_value",
                    order="ascending"
                ),
                axis=alt.Axis(
                    labelFont=font,
                    labelColor=navy,
                    labelFontSize=10,
                    labelOverlap=False,
                    labelLimit=150,
                    ticks=False,
                    domain=False
                )
            ),
            x=alt.X(
                "descrep:Q",
                title="Perceived rank − true rank",
                scale=alt.Scale(domain=[-11, 11]),
                axis=alt.Axis(
                    labelFont=font,
                    titleFont=font,
                    labelColor=muted,
                    titleColor=navy,
                    labelFontSize=10,
                    titleFontSize=11,
                    grid=True,
                    gridColor="#E8EDF4",
                    gridOpacity=0.9,
                    domain=False,
                    tickCount=5
                )
            ),
            x2=alt.datum(0),
            color=alt.Color(
                "descrep:Q",
                scale=alt.Scale(
                    domain=[-8, 8],
                    scheme="redblue",
                    reverse=True
                ),
                legend=None
            ),
            opacity=alt.condition(
                highlight,
                alt.value(1),
                alt.value(0.35)
            ),
            tooltip=[
                alt.Tooltip("name:N", title="District"),
                alt.Tooltip("truerank:Q", title="True rank"),
                alt.Tooltip("percrank:Q", title="Perceived rank"),
                alt.Tooltip("descrep:Q", title="Discrepancy", format="+.0f"),
                alt.Tooltip(
                    f"{tooltip_column}:Q",
                    title=tooltip_title,
                    format=tooltip_format
                )
            ]
        )
        .add_params(highlight, sort_order)
        .properties(
            width=260,
            height=400,
            title=alt.Title(
                "Ranking discrepancies",
                subtitle="negative = overestimated; positive = underestimated",
                font=font,
                color=navy,
                fontSize=17,
                subtitleColor=muted,
                subtitleFontSize=10,
                anchor="start"
            )
        )
    )

    chartmap = background + map_chart

    c = (
        (chartmap | chart3)
        .resolve_scale(color="independent")
        .configure_view(
            stroke=None
        )
        .configure(
            background="#F5F7FB",
            font=font,
            axis=alt.AxisConfig(
                titleFont=font,
                labelFont=font
            ),
            title=alt.TitleConfig(
                font=font,
                color=navy
            )
        )
    )

    st.altair_chart(c, key="district_visualisation")