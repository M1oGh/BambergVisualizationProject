import streamlit as st
import folium
import geopandas as gpd
from branca.element import MacroElement, Template
from streamlit_folium import st_folium
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import csv
import random

if "attribute_index" not in st.session_state:
    st.session_state.attribute_index = 0

if "harea" not in st.session_state:
    st.session_state.harea = random.randint(1, 28)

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
    page_title="Bambergle",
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
        padding: 0px 10px;
        border-bottom: 1px solid #e5e5e5;
        margin-bottom: 25px;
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
         <h1 class="header-title">Bambergle</h1>
        <a href="http://127.0.0.1:8501/?sid={st.query_params.get('sid', '')}"
           target="_self"
           class="hub-button">
            Hub
        </a>
    </div>
""", unsafe_allow_html=True)

st.markdown(
        f"""
        <div class="question-card">
            <div class="question-text">
                Find the hidden area
            </div>
            <div style="color:#66748B; margin-top:0.4rem; font-size:0.9rem;">
                Click an area on the map. The arrows show how its values
                compare with the hidden area.
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

areas = gpd.read_file("city_areas.geojson").to_crs("EPSG:4326")

areas["statevar"] = 2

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

m = folium.Map(
    location=[49.896, 10.920],
    zoom_start=12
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
            aliases=[""],
        )
    )

geojson.add_to(m)

class ClickColor(MacroElement):
    def __init__(self, geojson, harea):
        super().__init__()
        self._name = "ClickColor"
        self.geojson = geojson
        self.harea = harea

        self._template = Template("""
            {% macro script(this, kwargs) %}

            var geojsonLayer = {{ this.geojson.get_name() }};

            var selected = null

            geojsonLayer.eachLayer(function(layer) {

                hiddenarea = {{ this.harea }};

                layer.on('click', function(e) {
                    if (layer.feature.properties.id == hiddenarea) {
                        layer.setStyle({
                            fillColor: 'green',
                            fillOpacity: 0.5,
                            color: 'black',
                            weight: 2
                        });
                    }
                    if (layer.feature.properties.id != hiddenarea) {
                            layer.setStyle({
                                fillColor: 'red',
                                fillOpacity: 0.5,
                                color: 'black',
                                weight: 2
                            });
                        }

                    layer._path.blur();

                    selected = layer;
                });

            });

            {% endmacro %}
            """)

class AttributeOverlay(MacroElement):
    def __init__(self, geojson, data, target_id):
        super().__init__()
        self._name = "AttributeOverlay"
        self.geojson = geojson
        self.data = data
        self.target_id = target_id

        self._template = Template("""
        {% macro html(this, kwargs) %}

        <div id="attribute-overlay" style="
            position: absolute;
            top: 10px;
            right: 10px;
            z-index: 1000;
            background: white;
            padding: 12px;
            border-radius: 10px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            width: 220px;
            font-family: sans-serif;
            font-size: 12px;
        ">
            <div style="
                font-weight: bold;
                font-size: 14px;
                margin-bottom: 10px;
                color: #263449;
            ">
                Selected area
            </div>

            <div id="overlay-values">
                <span style="color: #66748B;">
                    Click an area to see its values
                </span>
            </div>
        </div>

        {% endmacro %}

        {% macro script(this, kwargs) %}

        var geojsonLayer = {{ this.geojson.get_name() }};

        var areaData = {{ this.data | tojson }};
        var targetId = {{ this.target_id | tojson }};

        var attributes = [
            "Rent (€)",
            "Bike Quality",
            "Bus Connection",
            "Restaurants",
            "Grocery Stores"
        ];

        var targetValues = areaData[String(targetId)];

        geojsonLayer.eachLayer(function(layer) {

            layer.on('click', function(e) {

                var areaId = layer.feature.properties.id;
                var values = areaData[String(areaId)];

                if (!values || !targetValues) {
                    return;
                }

                var html = "";

                for (var i = 0; i < attributes.length; i++) {

                    var guessedValue = values[i];
                    var targetValue = targetValues[i];

                    var backgroundColor;
var textColor;
var borderColor;
var indicator;

if (guessedValue == targetValue) {
    backgroundColor = "#D1FAE5";
    textColor = "#047857";
    borderColor = "#A7F3D0";
    indicator = "✓";
}
else if (guessedValue < targetValue) {
    backgroundColor = "#FEE2E2";
    textColor = "#B91C1C";
    borderColor = "#FECACA";
    indicator = "↑";
}
else {
    backgroundColor = "#DBEAFE";
    textColor = "#1D4ED8";
    borderColor = "#BFDBFE";
    indicator = "↓";
}

                    html += `
                        <div style="
                            display: flex;
                            align-items: center;
                            justify-content: space-between;
                            margin-bottom: 6px;
                            gap: 8px;
                        ">

                            <span style="
                                color: #66748B;
                                font-size: 11px;
                                flex: 1;
                            ">
                                ${attributes[i]}
                            </span>

                            <div style="
    min-width: 65px;
    padding: 5px 7px;
    border-radius: 6px;
    text-align: center;
    font-weight: 600;
    font-size: 12px;
    box-sizing: border-box;
    background-color: ${backgroundColor};
    color: ${textColor};
    border: 1px solid ${borderColor};
">
    ${indicator} ${guessedValue}
</div>

                        </div>
                    `;
                }

                document.getElementById("overlay-values").innerHTML = html;

            });

        });

        {% endmacro %}
        """)

target_id = st.session_state.harea

area_data = {
    i: data[i]
    for i in range(1, len(data))
}

AttributeOverlay(
    geojson,
    area_data,
    target_id
).add_to(m)

ClickColor(
    geojson,
    target_id
).add_to(m)

col_map, col_chart = st.columns([2, 1], gap="medium")

with col_map:
    with st.container(border=True):
        map_data = st_folium(
            m,
            width='stretch',
            height=495
        )

if map_data.get("last_active_drawing"):

    properties = map_data["last_active_drawing"]["properties"]

    area_id = properties["id"]

    if area_id not in st.session_state.guesses:
        st.session_state.guesses.append(area_id)

    if map_data and map_data.get("last_active_drawing"):
        properties = map_data["last_active_drawing"]["properties"]
        area_id = properties["id"]

        if area_id not in st.session_state.guesses:
            st.session_state.guesses.append(area_id)

        attributes = [
            "Rent (€)",
            "Bike Quality",
            "Bus Connection",
            "Restaurants",
            "Grocery Stores",
        ]

            # Calculate the known range for each attribute

        known_ranges = []
            
        for j, attribute in enumerate(attributes):
            
            lower_values = []
            upper_values = []
            exact_values = []
            
            for guess_id in st.session_state.guesses:
            
                guessed_value = data[guess_id][j]
                target_value = data[target_id][j]
            
                if guessed_value < target_value:
                    lower_values.append(guessed_value)
            
                elif guessed_value > target_value:
                    upper_values.append(guessed_value)
            
                else:
                    exact_values.append(guessed_value)
            
            known_ranges.append({
                "attribute": attribute,
                "lower": max(lower_values) if lower_values else None,
                "upper": min(upper_values) if upper_values else None,
                "exact": exact_values[0] if exact_values else None
            })

        fig = make_subplots(
            rows=5,
            cols=1,
            subplot_titles=attributes,
            vertical_spacing=0.13
        )

        for j, item in enumerate(known_ranges):

            row = j + 1

    # Determine the full scale for this attribute
            all_values = [data[i][j] for i in range(1, len(data))]

            min_val = min(all_values)
            max_val = max(all_values)

            padding = (max_val - min_val) * 0.08

            if padding == 0:
                padding = 0.1

    # Background track
            fig.add_trace(
                go.Scatter(
                    x=[min_val, max_val],
                    y=[0, 0],
                    mode="lines",
                    line=dict(color="#E5E7EB", width=10),
                    hoverinfo="skip",
                    showlegend=False
                ),
                row=row, col=1
            )

    # Exact value found
            if item["exact"] is not None:

                fig.add_trace(
                    go.Scatter(
                        x=[item["exact"]],
                        y=[0],
                        mode="markers+text",
                        marker=dict(
                            color="#10B981",
                            size=12,
                            line=dict(color="white", width=2)
                        ),
                        text=[f'✓ {item["exact"]}'],
                        textposition="top center",
                        textfont=dict(color="#047857", size=12),
                        showlegend=False
                    ),
                    row=row, col=1
                )

                # Both lower and upper bounds known
            elif item["lower"] is not None and item["upper"] is not None:

                    # Line connecting the two bounds
                fig.add_trace(
                    go.Scatter(
                        x=[item["lower"], item["upper"]],
                        y=[0, 0],
                        mode="lines",
                        line=dict(color="#93C5FD", width=6),
                        showlegend=False
                    ),
                    row=row, col=1
                )

    # Lower bound: value displayed to the left
                fig.add_trace(
                    go.Scatter(
                        x=[item["lower"]],
                        y=[0],
                        mode="markers+text",
                        marker=dict(color="#3B82F6", size=10),
                        text=[str(item["lower"])],
                        textposition="middle left",
                        textfont=dict(size=11, color="#3B82F6"),
                        showlegend=False,
                        cliponaxis=False
                    ),
                    row=row, col=1
                )

    # Upper bound: value displayed to the right
                fig.add_trace(
                    go.Scatter(
                        x=[item["upper"]],
                        y=[0],
                        mode="markers+text",
                        marker=dict(color="#3B82F6", size=10),
                        text=[str(item["upper"])],
                        textposition="middle right",
                        textfont=dict(size=11, color="#3B82F6"),
                        showlegend=False,
                        cliponaxis=False
                    ),
                    row=row, col=1
                )

    # Only lower bound known
            elif item["lower"] is not None:

                     # Line from lower bound to the right edge
                fig.add_trace(
                    go.Scatter(
                        x=[item["lower"], max_val],
                        y=[0, 0],
                        mode="lines",
                        line=dict(color="#93C5FD", width=6),
                        showlegend=False
                    ),
                    row=row, col=1
                )

    # Lower bound marker and label
                fig.add_trace(
                    go.Scatter(
                        x=[item["lower"]],
                        y=[0],
                        mode="markers+text",
                        marker=dict(color="#3B82F6", size=10),
                        text=[str(item["lower"])],
                        textposition="top center",
                        textfont=dict(size=11, color="#3B82F6"),
                        showlegend=False,
                        cliponaxis=False
                    ),
                    row=row, col=1
                )

    # Only upper bound known
            elif item["upper"] is not None:

                    # Line from left edge to upper bound
                fig.add_trace(
                    go.Scatter(
                        x=[min_val, item["upper"]],
                        y=[0, 0],
                        mode="lines",
                        line=dict(color="#93C5FD", width=6),
                        showlegend=False
                    ),
                    row=row, col=1
                )

    # Upper bound marker and label
                fig.add_trace(
                    go.Scatter(
                        x=[item["upper"]],
                        y=[0],
                        mode="markers+text",
                        marker=dict(color="#3B82F6", size=10),
                        text=[str(item["upper"])],
                        textposition="top center",
                        textfont=dict(size=11, color="#3B82F6"),
                        showlegend=False,
                        cliponaxis=False
                    ),
                    row=row, col=1
                )

            else:
                fig.add_annotation(
                    text="No information yet",
                    x=0.5,
                    y=0,
                    xref=f"x{row} domain" if row > 1 else "x domain",
                    yref=f"y{row}" if row > 1 else "y",
                    showarrow=False,
                    font=dict(size=11, color="#9CA3AF")
                )

            fig.update_xaxes(
                range=[min_val - padding, max_val + padding],
                showgrid=False,
                zeroline=False,
                showticklabels=False,
                showline=False,
                row=row,
                col=1
            )

            fig.update_yaxes(
                visible=False,
                range=[-0.5, 0.7],
                row=row,
                col=1
            )


        fig.update_layout(
            height=390,
            margin=dict(l=10, r=10, t=35, b=5),
            plot_bgcolor="white",
            paper_bgcolor="white",
            showlegend=False,
            hovermode=False
        )

        with col_chart:
            with st.container(border=True):
                st.markdown("#### Gathered Information")
                st.caption("Your guesses narrow down the possible values of the hidden area.")

                st.plotly_chart(
                    fig,
                    width="stretch",
                    config={"displayModeBar": False}
                )

        target_id = st.session_state.harea

        st.markdown(
            f'<div class="guess-count">'
            f'Guesses made: {len(st.session_state.guesses)}'
            f'</div>',
            unsafe_allow_html=True
        )

        with st.container(border=True):
            cols = st.columns(5, gap="small")

        # Attribute headings
            for j, attribute in enumerate(attributes):
                with cols[j]:
                    st.markdown(
                        f"""
                        <div class="guess-attribute"
                            title="{info[j]}">
                            {attribute} 🛈
                        </div>
                        """,
                        unsafe_allow_html=True
                            #help="Hover over each option to learn more about the models.",
                    )

        # Each guess gets a row of five tiles
            for guess_id in st.session_state.guesses:
                cols = st.columns(5, gap="small")

                for j in range(5):
                    guessed_value = data[guess_id][j]
                    target_value = data[target_id][j]

                    if guessed_value == target_value:
                        css_class = "guess-tile-correct"
                        indicator = "✓"
                    elif guessed_value < target_value:
                        css_class = "guess-tile-high"
                        indicator = "↑"
                    else:
                        css_class = "guess-tile-low"
                        indicator = "↓"

                # Format decimal attributes consistently
                    if j in (1, 2):
                        display_value = f"{guessed_value}"
                    else:
                        display_value = str(guessed_value)

                    with cols[j]:
                        st.markdown(
                            f'<div class="guess-tile {css_class}">'
                            f'{indicator} {display_value}'
                            f'</div>',
                            unsafe_allow_html=True
                        )

        if area_id == target_id:
            st.markdown(
                f'<div class="guess-win">'
                f'✓ Correct! You found {properties["name"]}.'
                f'</div>',
                unsafe_allow_html=True
            )
        else:
            st.markdown(
                f'<div class="guess-miss">'
                f'Not quite! You selected {properties["name"]}. '
                f'Try another area.'
                f'</div>',
                unsafe_allow_html=True
            )
