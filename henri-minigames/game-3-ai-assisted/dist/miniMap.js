import { BASE_TILE_URL } from "./map.js";
import { HIGHLIGHT_STYLE, NEUTRAL_COLOR } from "./areaCartogramView.js";
const BASE_STYLE = { color: NEUTRAL_COLOR, weight: 1.2, fillColor: NEUTRAL_COLOR, fillOpacity: 0.1 };
export class MiniMap {
    // `box` is the square container element; it holds the map and is shown or hidden as a whole.
    constructor(box, cells) {
        this.box = box;
        this.cells = cells;
        this.map = null; // built on first show, once its box has a real size
        this.polygons = new Map();
        this.highlightId = null;
        this.hoverCb = null; // told which area the mouse is over here
        this.bounds = L.latLngBounds(cells.flatMap((c) => c.corners));
        this.tip = document.createElement("div");
        this.tip.className = "minimap-tip";
        this.tip.hidden = true;
        box.parentElement.appendChild(this.tip);
    }
    // Registers the callback that hears which area the mouse is over in this map (null when it leaves).
    onHover(callback) {
        this.hoverCb = callback;
    }
    // Shows or hides the overview map; when shown, it is (re)fitted to the city in case its box changed size.
    setVisible(visible) {
        this.box.hidden = !visible;
        if (!visible) {
            this.tip.hidden = true;
            return;
        }
        if (!this.map)
            this.build();
        this.map.invalidateSize();
        this.map.fitBounds(this.bounds, { animate: false, padding: [6, 6] });
    }
    // Highlights one area (null clears it), e.g. because the mouse is over it in the main map.
    setHighlight(id) {
        const previous = this.highlightId;
        this.highlightId = id;
        for (const areaId of [previous, id]) {
            if (areaId)
                this.polygons.get(areaId)?.setStyle(areaId === id ? HIGHLIGHT_STYLE : BASE_STYLE);
        }
    }
    // Creates the Leaflet map with every interaction switched off, the basemap and one polygon per area.
    build() {
        const map = L.map(this.box.querySelector(".minimap-map"), {
            zoomControl: false,
            attributionControl: false, // the main map already credits the same tiles
            dragging: false,
            scrollWheelZoom: false,
            doubleClickZoom: false,
            boxZoom: false,
            keyboard: false,
            touchZoom: false,
            zoomSnap: 0, // fractional zoom, so the city fills the square
        });
        L.tileLayer(BASE_TILE_URL).addTo(map);
        for (const cell of this.cells) {
            const polygon = L.polygon(cell.corners, BASE_STYLE).addTo(map);
            this.polygons.set(cell.id, polygon);
            polygon.on("mouseover", () => {
                this.setHighlight(cell.id);
                this.hoverCb?.(cell.id);
                this.tip.textContent = cell.label ?? "";
                this.tip.hidden = !cell.label;
            });
            polygon.on("mousemove", (e) => this.moveTip(e.originalEvent));
            polygon.on("mouseout", () => {
                this.setHighlight(null);
                this.hoverCb?.(null);
                this.tip.hidden = true;
            });
        }
        this.map = map;
    }
    // Places the name tooltip next to the mouse, to its lower left (the box sits at the right edge of the map).
    moveTip(event) {
        const parent = this.box.parentElement.getBoundingClientRect();
        const x = event.clientX - parent.left;
        const y = event.clientY - parent.top;
        this.tip.style.left = `${Math.max(4, x - this.tip.offsetWidth - 12)}px`;
        this.tip.style.top = `${y + 14}px`;
    }
}
