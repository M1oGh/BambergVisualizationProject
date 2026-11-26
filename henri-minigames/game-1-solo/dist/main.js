// npm run watch
import { createMap, animateLines, getOuterPoints, invertHex, getAvgVectorForLocation } from "./map.js";
import { getNKeyLocations, getGuessesForLocation, postGuesses, getUserBySid, shuffle } from "./api.js";
import { HUB_LINK } from "./config.js";
// Builds a KeyLocationDB object.
function createKeyLocationDB(loc_id, lat, lng, name, category) {
    return { loc_id, lat, lng, name, category };
}
// Builds a UserGuessDB object.
function createUserGuessDB(user_id, location_id, lat, lng) {
    return { user_id, location_id, lat, lng };
}
// Builds an ErrorCircle object.
function createErrorCircle(circle, user_id) { return { circle, user_id }; }
// Builds an ErrorPolygon object.
function createErrorPolygon(poly, user_id) { return { poly, user_id }; }
// Builds a LocationMarker object.
function createLocationMarker(marker, location_id, opacity) { return { marker, location_id, opacity }; }
// Returns the key location with the given id, throws if there is none.
function getLocationById(id, locations) {
    const location = locations.find(l => l.loc_id == id);
    if (location == null)
        throw new Error(`Location id ${id} doesnt exist`);
    return location;
}
// Reads the extra guess line fields (locId, locIdx, originalColor) from a polyline.
function lineOptions(line) {
    return line.options;
}
// Shows or hides the action and status panels.
function setPanelsVisible(visible) {
    const visibility = visible ? "visible" : "hidden";
    document.getElementById("action-panel").style.visibility = visibility;
    document.getElementById("status-panel").style.visibility = visibility;
}
// Turns a location's guesses into east (xs) and north (ys) offsets in meters from the real locatiom
function guessesToMeterOffsets(guesses, loc) {
    const m_per_deg_lat = 111250;
    const m_per_deg_lng = 70180;
    return {
        xs: guesses.map(g => (g.lng - loc.lng) * m_per_deg_lng),
        ys: guesses.map(g => (g.lat - loc.lat) * m_per_deg_lat),
    };
}
// ---------- session and constants ----------
// fallback sid is identifiable as not having gone through login.py, same as the hub's fallback
const sid = new URLSearchParams(window.location.search).get("sid") ?? `fall-back-${crypto.randomUUID()}`;
const BAMBERG_BOUNDS = L.latLngBounds([49.87872591226669, 10.866393497324488], // south-west
[49.90828404972518, 10.930665755429688] // north-east
);
const summary_center = L.latLng(49.89262115116651, 10.898600732046361); // where the guess lines gather after playing
const user_center = L.latLng(49.89377105218914, 10.88044213582113); // anchor of the current user's lines in "Per User"
const others_center = L.latLng(49.892375529088966, 10.91753229620777); // anchor of the other users' lines in "Per User"
const highlight_color = "#f5008a";
const location_colors = ["#fa9938", "#ae9e0c", "#2a7b9b", "#511849"];
const user_color = "#b02477";
const other_color = "#117187";
const animation_ms = 600;
// ---------- declarations needed later ---------
let average_arrows = [];
const ellipse_polygons = []; // standard deviational ellipses per location ("Per Location" view)
// ---------- data loaded on start ---------
const current_user_guesses = [];
const key_locations = [];
const other_guesses_by_location = new Map(); // loc_id -> all guesses of other users for it
const drawn_guesses_by_location = new Map(); // loc_id -> drawn guesses of other users for it
let current_user;
const played_location_ids = new Set(); // locations already played in this session, so the next round gets new ones
/**
 * picks the 4 key locations of a round, preferring ones not played yet in this session
 * (only when every location was played already, locations repeat)
 */
async function pickRoundLocations() {
    const candidates = await getNKeyLocations(4 + played_location_ids.size, true);
    let fetched_locations = candidates.filter(loc => !played_location_ids.has(loc.loc_id)).slice(0, 4);
    if (fetched_locations.length < 4)
        fetched_locations = await getNKeyLocations(4, true);
    key_locations.length = 0;
    for (const loc of fetched_locations) {
        key_locations.push(createKeyLocationDB(loc.loc_id, loc.lat, loc.lng, loc.name, loc.category));
        played_location_ids.add(loc.loc_id);
    }
}
// Loads all real guesses per key location of this round, from every user except the current one.
async function loadOtherGuesses() {
    other_guesses_by_location.clear();
    drawn_guesses_by_location.clear();
    for (const location of key_locations) {
        const location_guesses = await getGuessesForLocation(location.loc_id);
        other_guesses_by_location.set(location.loc_id, location_guesses.filter(g => g.user_id !== current_user.user_id));
    }
}
// Loads the key locations, the current user and all other users' guesses per location.
async function init() {
    await pickRoundLocations();
    current_user = await getUserBySid(sid);
    document.getElementById("user-name-txt").innerHTML = "User: " + current_user.username + " . ID: " + current_user.user_id;
    const vis_guesses_only = document.getElementById("vis-guess-only");
    vis_guesses_only.hidden = true;
    setPanelsVisible(false);
    await loadOtherGuesses();
}
await init();
// ---------- game state ----------
// other_lines[location index] = the drawn guess lines of other users for that location (up to max_lines_per_location)
const other_lines = [];
document.getElementById("s-r").style.visibility = "hidden";
const game_state = {
    location_index: 0, status: "idle"
};
let is_drawing = false;
document.getElementById("draw_btn").disabled = true;
const visible_guesses_toggle = document.getElementById("vis-guess-only");
let visible_guesses_only = false;
visible_guesses_toggle.classList.toggle("is-active", visible_guesses_only);
visible_guesses_toggle.setAttribute("aria-pressed", String(visible_guesses_only));
visible_guesses_toggle.addEventListener("click", () => {
    visible_guesses_only = !visible_guesses_only;
    visible_guesses_toggle.classList.toggle("is-active", visible_guesses_only);
    visible_guesses_toggle.setAttribute("aria-pressed", String(visible_guesses_only));
    drawEllipses(document.querySelector("#center-toggle .is-active").dataset.center === "location");
    if (compare_view === compare_view_enum.per_loc)
        drawAverageArrows(); // avg arrows follow the same guesses as the ellipses
});
let current_guess_lines = [];
let current_guess_points = [];
const map = createMap(BAMBERG_BOUNDS);
const start_zoom = map.getZoom();
var compare_view_enum;
(function (compare_view_enum) {
    compare_view_enum[compare_view_enum["per_center"] = 0] = "per_center";
    compare_view_enum[compare_view_enum["per_loc"] = 1] = "per_loc";
})(compare_view_enum || (compare_view_enum = {}));
let compare_view = compare_view_enum.per_center; // 0: spread (per user), 1: gathered (per location)
const max_lines_per_location = 10; // max number of other users' guesses drawn per location (the average uses all)
const error_polygons = [];
const error_circles = [];
const average_lines = [];
const location_markers = [];
// ---------- game flow ----------
// Main button: advances the game idle -> playing -> (all guessed) done_playing -> summary -> comparison -> idle.
async function startGame() {
    if (game_state.status !== "playing")
        document.getElementById("draw_btn").disabled = true;
    switch (game_state.status) {
        case "idle": // pressed "Start Playing!"
            game_state.status = "playing";
            document.getElementById("start_game").innerHTML = "Now playing";
            document.getElementById("loc-name").innerHTML = key_locations[game_state.location_index].name + " (" + key_locations[game_state.location_index].category + ")";
            document.getElementById("status-text").innerHTML = "Searching...";
            document.getElementById("draw_btn").disabled = false;
            setPanelsVisible(true);
            break;
        case "done_playing": // pressed "Summary"
            setMapOpacity(0.4, map);
            animateLines(current_guess_lines, 0, summary_center, 1000); // 0: location of guess, 1 : real location
            for (let i = 0; i < key_locations.length; i++) {
                current_guess_points[i].remove();
            }
            document.getElementById("start_game").innerHTML = "Comparison!";
            game_state.status = "summary";
            setPanelsVisible(false);
            break;
        case "summary": { // pressed "Comparison!"
            setMapOpacity(0.05, map);
            document.getElementById("s-r").style.visibility = "visible";
            compare_view = compare_view_enum.per_center;
            updateViewSwitch();
            animateLines(current_guess_lines, 0, user_center, animation_ms);
            // draw other user attempts: up to max_lines_per_location randomly selected guesses per location
            for (let loc_idx = 0; loc_idx < key_locations.length; loc_idx++) {
                const location = key_locations[loc_idx];
                const location_latlng = L.latLng(location.lat, location.lng);
                const location_guesses = other_guesses_by_location.get(location.loc_id) ?? [];
                const drawn_guesses = shuffle([...location_guesses]).slice(0, max_lines_per_location);
                drawn_guesses_by_location.set(location.loc_id, drawn_guesses);
                other_lines[loc_idx] = [];
                for (const guess of drawn_guesses) {
                    const guess_latlng = L.latLng(guess.lat, guess.lng);
                    const line_options = {
                        color: location_colors[loc_idx],
                        weight: 3,
                        locId: location.loc_id,
                        locIdx: loc_idx,
                        originalColor: location_colors[loc_idx]
                    };
                    const guess_line = L.polyline([location_latlng, guess_latlng], line_options);
                    const distance = Math.trunc(location_latlng.distanceTo(guess_latlng));
                    guess_line.bindTooltip(`${location.name}, Off By ${distance} Meters`, {
                        sticky: true,
                    });
                    let border_line = null;
                    guess_line.on('mouseover', e => {
                        if (compare_view === compare_view_enum.per_center) {
                            border_line = L.polyline(e.target.getLatLngs(), { weight: 6, color: "black", interactive: false });
                            border_line.addTo(map);
                            border_line.bringToBack();
                            for (const line of other_lines[e.target.options.locIdx]) {
                                line.setStyle({ color: highlight_color });
                            }
                            for (const line of current_guess_lines) {
                                if (lineOptions(line).locId === e.target.options.locId)
                                    line.setStyle({ color: highlight_color });
                            }
                        }
                    });
                    guess_line.on('mouseout', e => {
                        if (compare_view === compare_view_enum.per_center) {
                            border_line.remove();
                            for (const line of other_lines[e.target.options.locIdx]) {
                                line.setStyle({ color: e.target.options.originalColor });
                            }
                            for (const line of current_guess_lines) {
                                if (lineOptions(line).locId === e.target.options.locId)
                                    line.setStyle({ color: lineOptions(line).originalColor });
                            }
                        }
                    });
                    other_lines[loc_idx].push(guess_line);
                    guess_line.addTo(map);
                }
            }
            animateLines(other_lines.flat(), 0, others_center, animation_ms);
            await new Promise(resolve => setTimeout(resolve, animation_ms));
            map.setMaxBounds(BAMBERG_BOUNDS.pad(0.5)); // expands by 50% in each direction
            // later: loop over all users selected for comparison
            let hull_points = [];
            let total_error = 0;
            for (let u = 0; u < 1; u++) {
                hull_points = [];
                for (let i = 0; i < current_user_guesses.length; i++) {
                    hull_points[i] = current_guess_lines[i].getLatLngs()[1];
                    total_error += L.latLng(current_user_guesses[i].lat, current_user_guesses[i].lng).distanceTo([key_locations[i].lat, key_locations[i].lng]);
                }
                hull_points.push(user_center); // user's respective center
                const hull = getOuterPoints(hull_points);
                const error_polygon = L.polygon(hull, {
                    color: invertHex(user_color),
                    opacity: 0.5,
                    weight: 1,
                    interactive: false
                });
                error_polygons.push(createErrorPolygon(error_polygon, current_user_guesses[0].user_id));
                const error_circle = L.circle(user_center, {
                    color: user_color,
                    fillOpacity: 0.1,
                    radius: total_error / key_locations.length, // average error of the current user
                    weight: 1,
                    opacity: 1,
                    interactive: false
                });
                error_circles.push(createErrorCircle(error_circle, current_user_guesses[0].user_id));
                error_circles[u].circle.addTo(map);
            }
            // average polyline per location, anchored at others_center, pointing to the average offset
            // of ALL other users' guesses for that location (not only the drawn ones)
            for (let loc_idx = 0; loc_idx < key_locations.length; loc_idx++) {
                const location_guesses = other_guesses_by_location.get(key_locations[loc_idx].loc_id) ?? [];
                if (location_guesses.length === 0)
                    continue; // no one has guessed this location yet
                const avg_offset = getAvgVectorForLocation(location_guesses, key_locations[loc_idx]);
                const avg_latlng = L.latLng(others_center.lat + avg_offset.dlat, others_center.lng + avg_offset.dlng);
                const average_line = L.polyline([others_center, avg_latlng], { color: location_colors[loc_idx], opacity: 0.3, weight: 25 }).addTo(map);
                const avg_guess_dist = avg_latlng.distanceTo(others_center).toFixed(2); // average of all guessed points 100m east and 100m west -> cancels
                average_line.bindTooltip(key_locations[loc_idx].name + " - Average Offset (Bias): " + avg_guess_dist + " Meters");
                average_line.bringToBack();
                average_lines.push(average_line);
            }
            renderSummary();
            game_state.status = "comparison";
            document.getElementById("start_game").innerHTML = "Finish";
            break;
        }
        case "comparison": // pressed "Finish": clear everything and go back to idle
            map.setMaxBounds(BAMBERG_BOUNDS);
            document.getElementById("s-r").style.visibility = "hidden";
            document.getElementById("summary-panel").hidden = true;
            setMapOpacity(1, map);
            for (const ellipse of ellipse_polygons)
                ellipse.remove();
            ellipse_polygons.length = 0;
            for (let i = 0; i < key_locations.length; i++) {
                current_guess_lines[i].remove();
                if (location_markers[i])
                    location_markers[i].marker.remove();
                if (error_circles[i])
                    error_circles[i].circle.remove();
                if (error_polygons[i])
                    error_polygons[i].poly.remove();
            }
            for (const line of other_lines.flat()) {
                line.remove();
            }
            for (const line of average_lines) {
                line.remove();
            }
            if (average_arrows) {
                for (const line of average_arrows)
                    line.remove();
            }
            current_user_guesses.length = 0;
            current_guess_points = [];
            current_guess_lines = [];
            error_polygons.length = 0;
            error_circles.length = 0;
            location_markers.length = 0;
            other_lines.length = 0;
            average_lines.length = 0;
            compare_view = compare_view_enum.per_center;
            updateViewSwitch(); // also hides the "only visible guesses" button again
            // next round: new key locations and their guesses (button locked while they load)
            const start_btn = document.getElementById("start_game");
            start_btn.disabled = true;
            start_btn.innerHTML = "Loading...";
            await pickRoundLocations();
            await loadOtherGuesses();
            start_btn.disabled = false;
            game_state.status = "idle";
            start_btn.innerHTML = "Start Playing";
            break;
    }
}
// Distance in meters between a guess and the real position of its location.
function guessError(guess, location) {
    return L.latLng(guess.lat, guess.lng).distanceTo([location.lat, location.lng]);
}
// Fills the comparison summary: per location the average error of the other guessers and the share of them the user beat.
function renderSummary() {
    const paragraphs = [];
    for (let i = 0; i < key_locations.length; i++) {
        const location = key_locations[i];
        const others = other_guesses_by_location.get(location.loc_id) ?? [];
        const own_guess = current_user_guesses.find(g => g.location_id === location.loc_id);
        const name = `<span class="summary-loc" data-loc-idx="${i}" style="color:${location_colors[i]}">${location.name}</span>`;
        if (others.length === 0 || !own_guess) {
            paragraphs.push(`<p><span class="summary-tag">${location.category}</span>${name}: no other guesses yet.</p>`);
            continue;
        }
        const own_error = guessError(own_guess, location);
        const other_errors = others.map(g => guessError(g, location));
        const avg_error = other_errors.reduce((a, b) => a + b, 0) / other_errors.length;
        const beaten = other_errors.filter(e => e > own_error).length;
        const percent = Math.round(100 * beaten / other_errors.length);
        paragraphs.push(`<p><span class="summary-tag">${location.category}</span>${name}: the average error is ` +
            `<strong>${Math.round(avg_error)} m</strong>. You were off by <strong>${Math.round(own_error)} m</strong>, ` +
            `which is closer than <strong>${percent}%</strong> of ${other_errors.length} other guessers.</p>`);
    }
    const text = document.getElementById("summary-text");
    text.innerHTML = paragraphs.join("");
    document.getElementById("summary-panel").hidden = false;
    text.querySelectorAll(".summary-loc").forEach(el => {
        const idx = Number(el.dataset.locIdx);
        el.addEventListener("mouseenter", () => highlightLocation(idx, true));
        el.addEventListener("mouseleave", () => highlightLocation(idx, false));
    });
}
// Highlights (or restores) all lines of one location on the map, depending on the current comparison view.
function highlightLocation(loc_idx, on) {
    const lines = [current_guess_lines[loc_idx], ...(other_lines[loc_idx] ?? [])];
    for (const line of lines) {
        if (!line)
            continue;
        if (on) {
            line.setStyle({ color: highlight_color, opacity: 1 });
            continue;
        }
        const is_own = line === current_guess_lines[loc_idx];
        const color = compare_view === compare_view_enum.per_center ? lineOptions(line).originalColor : (is_own ? user_color : other_color);
        const opacity = compare_view === compare_view_enum.per_center ? 1 : (location_markers[loc_idx]?.opacity ?? 0.2);
        line.setStyle({ color, opacity });
    }
    const loc_id = key_locations[loc_idx].loc_id;
    for (let lm of location_markers) {
        if (loc_id === lm.location_id && on) {
            lm.marker.setStyle({ color: highlight_color });
        }
        else if (loc_id === lm.location_id && !on) {
            lm.marker.setStyle({ color: "black" });
        }
    }
}
// Marks the segment of the current comparison view as active and shows the ellipse center switch only in "Per Location".
function updateViewSwitch() {
    document.querySelectorAll("#view-toggle .segment").forEach(btn => {
        btn.classList.toggle("is-active", Number(btn.dataset.view) === compare_view);
    });
    document.getElementById("center-toggle").hidden = compare_view !== 1;
    visible_guesses_toggle.hidden = compare_view !== compare_view_enum.per_loc;
}
// Enables or disables both segments of the view switch (used while the lines animate).
function setViewSwitchDisabled(disabled) {
    document.querySelectorAll("#view-toggle .segment").forEach(btn => { btn.disabled = disabled; });
}
// Resets the map to the zoom level it started with.
function resetZoom() {
    map.setZoom(start_zoom);
}
// Sets the opacity of all tile layers of the map.
function setMapOpacity(value, map) {
    map.eachLayer(function (layer) {
        if (layer instanceof L.TileLayer)
            layer.setOpacity(value);
    });
}
// "Draw point" button: the next map click places a guess.
function setDraw() {
    if (!is_drawing) {
        is_drawing = true;
        document.getElementById("status-text").innerHTML = "Click to guess a location!";
        document.getElementById("draw_btn").innerHTML = "Drawing...";
    }
}
// Makes a line/polygon react to the mouse again (true) or ignore it completely (false).
function setHoverable(layer, hoverable) {
    const el = layer.getElement();
    if (el)
        el.style.pointerEvents = hoverable ? "" : "none";
    if (!hoverable)
        layer.closeTooltip();
}
// Clicking a location marker in "Per Location" view toggles the opacity of that locations lines and ellipse.
function clickOnMarker(clicked) {
    let location_index = 0;
    const opacity = (clicked.opacity == 1) ? 0.2 : 1;
    const hoverable = opacity === 1;
    for (let i = 0; i < key_locations.length; i++)
        if (key_locations[i].loc_id === clicked.location_id)
            location_index = i;
    location_markers[location_index].opacity = opacity;
    current_guess_lines[location_index].setStyle({ opacity: opacity });
    for (const line of other_lines[location_index]) {
        line.setStyle({ opacity: opacity });
    }
    ellipse_polygons[location_index].setStyle({ opacity: opacity - 0.1 });
    setHoverable(ellipse_polygons[location_index], hoverable);
}
/**
 * deletes old ellipses and draws new based on chosen center points
 * Mean-centered: precision
 * Location-centered: accuracy
 *
 * @param real_center if true, use the locations as center of ellipse, else: use the mean of all guesses
 */
async function drawEllipses(real_center) {
    for (const old_ellipse of ellipse_polygons)
        old_ellipse.remove();
    ellipse_polygons.length = 0;
    for (let location of key_locations) {
        const location_guesses = visible_guesses_only ? drawn_guesses_by_location.get(location.loc_id) : other_guesses_by_location.get(location.loc_id);
        const { xs: xm, ys: ym } = guessesToMeterOffsets(location_guesses, location);
        const mean_x = xm.reduce((sum, val) => sum + val, 0) / xm.length;
        const mean_y = ym.reduce((sum, val) => sum + val, 0) / ym.length;
        const cx = real_center ? 0 : mean_x;
        const cy = real_center ? 0 : mean_y;
        // taken from paper directly:
        // get angle by bruteforce trying
        // taken from paper directly:
        // Yuill Eq. 4: SD of the points' distances from an axis rotated by theta around the center
        // (y' = y·cosθ − x·sinθ, with coordinates relative to the center)
        const sigma_at = (theta) => {
            let sum = 0;
            for (let i = 0; i < xm.length; i++) {
                const y_rot = (ym[i] - cy) * Math.cos(theta) - (xm[i] - cx) * Math.sin(theta);
                sum += y_rot ** 2;
            }
            return Math.sqrt(sum / xm.length);
        };
        // rotate the axis through 180° (in 0.1° steps) and keep the max and min SD
        // (180° is enough: an axis at theta and theta+180° is the same line)
        let paper_sd_max = -999999, paper_sd_min = 999999;
        let paper_angle_min = 0;
        for (let step = 0; step < 1800; step++) {
            const theta = (step / 10) * Math.PI / 180;
            const sd = sigma_at(theta);
            if (sd > paper_sd_max) {
                paper_sd_max = sd;
            }
            if (sd < paper_sd_min) {
                paper_sd_min = sd;
                paper_angle_min = theta;
            }
        }
        // max SD = long axis, min SD = short axis.
        // the ellipse is rotated by the angle of the MIN SD: there the points hug the axis,
        // so the axis lies along the long direction (the max SD angle is just that + 90°)
        // outline: 64 points on the ellipse, rotated by the angle, around the mean center (m), then back to lat/lng
        // assign for which method, they describe the ellipse shape, long axis, short axis, rotation
        let semi_major = paper_sd_max;
        let semi_minor = paper_sd_min;
        let rotation_angle = paper_angle_min;
        if (xm.length < 2)
            continue; // not enough guesses for an ellipse
        const m_per_deg_lat = 111250;
        const m_per_deg_lng = 70180;
        const outline = [];
        // leaflet cant draw ellipse, so do a polygon with 64 points
        for (let s = 0; s < 64; s++) {
            const t = 2 * Math.PI * s / 64; // angle in the circle (2pi = 6.283 is 360deg)
            // ellipse point formula: a,b axis -> x(t) angle parameter, x(t) = a * cos(t), y(t) = b * sin(t)
            const ex = semi_major * Math.cos(t);
            const ey = semi_minor * Math.sin(t);
            // rotate point around the origin (cx,cy) by angle theta. Add center coordinates to shift entire ellipse toward center, i.e. mean or real location
            // new x' = x*cos(theta) - y*sin(theta)
            // new y' = x*sin(theta) - y*cos(theta)
            const x = cx + ex * Math.cos(rotation_angle) - ey * Math.sin(rotation_angle);
            const y = cy + ex * Math.sin(rotation_angle) + ey * Math.cos(rotation_angle);
            // convert meter offset back to lat long coords and add to location coords
            outline.push(L.latLng(location.lat + y / m_per_deg_lat, location.lng + x / m_per_deg_lng));
        }
        const ellipse = L.polygon(outline, { color: other_color, weight: 2, fillOpacity: 0.05, interactive: true, opacity: 0.1 });
        let tooltip_string = `
    <p><strong>Standard Deviational Ellipse for ${location.name}</strong></p>
    <hr />
    <p>Standard Deviation (long axis, short axis): (${semi_major.toFixed(2)} m, ${semi_minor.toFixed(2)} m)</p>
    <p>Angle of Rotation (long axis, counterclockwise from east): ${(rotation_angle * (180 / Math.PI)).toFixed(2)}°</p>
    <p>Used Center: ${real_center === true ? "Real Location" : "Calculated Mean"}</p>
    <p> N: ${location_guesses.length}</p>
    `;
        ellipse.on('mouseover', e => {
            e.target.setStyle({ weight: 4 });
        });
        ellipse.on('mouseout', e => {
            e.target.setStyle({ weight: 2 });
        });
        ellipse.bindTooltip(tooltip_string, { sticky: true });
        ellipse.addTo(map);
        ellipse.bringToBack();
        ellipse_polygons.push(ellipse);
        const belonging_marker = location_markers[ellipse_polygons.length - 1];
        const is_active = belonging_marker !== undefined && belonging_marker.opacity === 1;
        ellipse.setStyle({ opacity: is_active ? 0.9 : 0.1 });
        setHoverable(ellipse, is_active);
    }
}
/**
 * deletes old average arrows and draws new ones per location (thick line from the location to the average guess)
 * uses the same guesses as the ellipses: only the visible ones if the toggle is on, else all
 */
function drawAverageArrows() {
    for (let line of average_arrows)
        line.remove();
    average_arrows.length = 0;
    for (let location of key_locations) {
        let guesses = visible_guesses_only ? drawn_guesses_by_location.get(location.loc_id) : other_guesses_by_location.get(location.loc_id);
        let average_off_by = getAvgVectorForLocation(guesses, location);
        let average_point = L.latLng(location.lat + average_off_by.dlat, location.lng + average_off_by.dlng);
        const average_line = L.polyline([L.latLng(location.lat, location.lng), average_point], { color: other_color, opacity: 0.5, weight: 20, interactive: true });
        const dist_meters = L.latLng(location.lat, location.lng).distanceTo(average_point).toFixed(2);
        average_line.bindTooltip(location.name + " - Average Offset (Bias): " + dist_meters + " Meters");
        average_line.addTo(map);
        average_line.bringToBack();
        average_arrows.push(average_line);
    }
}
// Switches the comparison between "Per User" (lines spread to the user centres) and "Per Location" (lines at the real locations).
async function toggleComparisonView() {
    setViewSwitchDisabled(true);
    try {
        if (compare_view === compare_view_enum.per_center) { // -> 1: gathered (per location)
            setMapOpacity(0.8, map);
            if (error_polygons[0]) {
                error_polygons[0].poly.remove();
                error_circles[0].circle.remove();
            }
            for (const line of average_lines) {
                line.remove();
            }
            compare_view = 1;
            updateViewSwitch();
            for (let i = 0; i < key_locations.length; i++) {
                const location_latlng = L.latLng(key_locations[i].lat, key_locations[i].lng);
                animateLines([current_guess_lines[i]], 0, location_latlng, animation_ms);
                current_guess_lines[i].setStyle({ color: user_color, opacity: 0.2 });
                animateLines(other_lines[i], 0, location_latlng, animation_ms);
                for (const line of other_lines[i]) {
                    line.setStyle({ color: other_color, opacity: 0.2 });
                }
            }
            await new Promise(resolve => setTimeout(resolve, animation_ms));
            const markers_missing = location_markers.length === 0;
            for (let i = 0; i < key_locations.length; i++) {
                // make lines opaque until clicked for better clarity
                if (markers_missing) {
                    const location_marker = createLocationMarker(L.circleMarker(L.latLng(key_locations[i].lat, key_locations[i].lng), {
                        radius: 5,
                        color: "black",
                        fillColor: "white",
                        fillOpacity: 0.4,
                    }), key_locations[i].loc_id, 0.2);
                    location_markers.push(location_marker);
                    location_markers[i].marker.on('click', () => clickOnMarker(location_markers[i]));
                }
                location_markers[i].marker.addTo(map);
            }
            drawAverageArrows();
            // standard deviation ellipse
            // center: mean
            const real_center = document.querySelector("#center-toggle .is-active").dataset.center === "location";
            drawEllipses(real_center);
        }
        else { // -> 0: spread (per center)
            setMapOpacity(0.05, map);
            compare_view = compare_view_enum.per_center;
            updateViewSwitch();
            for (let i = 0; i < key_locations.length; i++) {
                animateLines([current_guess_lines[i]], 0, user_center, animation_ms);
                current_guess_lines[i].setStyle({ color: location_colors[i], opacity: 1 });
                location_markers[i].marker.remove();
                animateLines(other_lines[i], 0, others_center, animation_ms);
                for (const line of other_lines[i]) {
                    line.setStyle({ color: location_colors[i], opacity: 1 });
                }
            }
            if (average_arrows.length !== 0) {
                for (let line of average_arrows) {
                    line.remove();
                }
            }
            for (const old_ellipse of ellipse_polygons)
                old_ellipse.remove();
            await new Promise(resolve => setTimeout(resolve, animation_ms));
            for (const line of average_lines) {
                line.addTo(map);
            }
            error_circles[0].circle.addTo(map);
        }
    }
    finally {
        setViewSwitchDisabled(false);
    }
}
// Map click while drawing: stores the guess for the current location, draws its line and moves to the next location.
map.on('click', async function (e) {
    const lat = e.latlng.lat;
    const lng = e.latlng.lng;
    if (is_drawing && game_state.status === "playing") {
        document.getElementById("draw_btn").innerHTML = "Draw point";
        const fill_color = "#" + ((1 << 24) * Math.random() | 0).toString(16).padStart(6, "0");
        const loc_idx = game_state.location_index;
        current_user_guesses.push(createUserGuessDB(current_user.user_id, key_locations[loc_idx].loc_id, lat, lng));
        current_guess_points.push(L.circleMarker([lat, lng], {
            radius: 3,
            color: location_colors[loc_idx],
            fillColor: fill_color,
            fillOpacity: 1,
        }));
        current_guess_points[loc_idx].addTo(map);
        const location_latlng = L.latLng(key_locations[loc_idx].lat, key_locations[loc_idx].lng);
        const line_options = {
            color: location_colors[loc_idx],
            weight: 3,
            locId: current_user_guesses[loc_idx].location_id,
            locIdx: loc_idx,
            originalColor: location_colors[loc_idx]
        };
        const guess_line = L.polyline([location_latlng, L.latLng(lat, lng)], line_options);
        const distance = Math.trunc(L.latLng(lat, lng).distanceTo(location_latlng));
        guess_line.bindTooltip(getLocationById(current_user_guesses[loc_idx].location_id, key_locations).name + " - Your Guess: " + distance + " Meters", {
            sticky: true,
        });
        let border_line = null;
        guess_line.on('mouseover', e => {
            if (game_state.status === "comparison" && compare_view === compare_view_enum.per_center) {
                border_line = L.polyline(e.target.getLatLngs(), { weight: 6, color: "black", interactive: false });
                border_line.addTo(map);
                border_line.bringToBack();
                for (const line of other_lines[e.target.options.locIdx]) {
                    line.setStyle({ color: highlight_color });
                }
                e.target.setStyle({ color: highlight_color });
            }
        });
        guess_line.on('mouseout', e => {
            if (game_state.status === "comparison" && compare_view === compare_view_enum.per_center) {
                border_line?.remove();
                for (const line of other_lines[e.target.options.locIdx]) {
                    line.setStyle({ color: e.target.options.originalColor });
                }
                e.target.setStyle({ color: e.target.options.originalColor });
            }
        });
        current_guess_lines.push(guess_line);
        current_guess_lines[loc_idx].addTo(map);
        is_drawing = false;
        if (loc_idx != key_locations.length - 1) {
            document.getElementById("loc-name").innerHTML = key_locations[loc_idx + 1].name + " (" + key_locations[loc_idx + 1].category + ")";
        }
        game_state.location_index++;
        // all locations guessed
        if (game_state.location_index == key_locations.length) {
            document.getElementById("start_game").innerHTML = "Summary";
            document.getElementById("loc-name").innerHTML = "Exploring...";
            setPanelsVisible(false);
            game_state.status = "done_playing";
            game_state.location_index = 0;
            // post the guesses of this round (every round is saved)
            await postGuesses(current_user_guesses);
        }
        document.getElementById("status-text").innerHTML = "Searching...";
    }
});
// Home button: back to the hub, keeping the session id.
function returnToHub() {
    window.location.href = HUB_LINK + "?sid=" + sid;
}
document.getElementById("start_game").addEventListener("click", startGame);
document.getElementById("draw_btn").addEventListener("click", setDraw);
document.getElementById("reset_bt").addEventListener("click", resetZoom);
document.querySelectorAll("#view-toggle .segment").forEach(btn => {
    // only the inactive segment switches the view
    btn.addEventListener("click", () => { if (Number(btn.dataset.view) !== compare_view)
        toggleComparisonView(); });
});
document.querySelectorAll("#center-toggle .segment").forEach(btn => {
    // UI only for now: moves the active state, the ellipse center logic is still to do
    btn.addEventListener("click", () => {
        document.querySelectorAll("#center-toggle .segment").forEach(b => b.classList.toggle("is-active", b === btn));
        drawEllipses(btn.dataset.center === "location");
    });
});
document.getElementById("home-btn").addEventListener("click", returnToHub);
