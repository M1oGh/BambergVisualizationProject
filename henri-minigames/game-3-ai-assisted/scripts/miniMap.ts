// Small overview map in the corner of the areas view: the plain, unwarped basemap with the original area outlines.
// It cannot be edited; it exists to be linked to the main map: hovering an area here highlights it in the main map and
// the other way round (brushing and linking). Hovering shows the area name in a small tooltip.
declare const L: typeof import("leaflet");
import { CellBoundary } from "./gridTypes.js";
import { BASE_TILE_URL } from "./map.js";
import { HIGHLIGHT_STYLE, NEUTRAL_COLOR } from "./areaCartogramView.js";

const BASE_STYLE: L.PathOptions = { color: NEUTRAL_COLOR, weight: 1.2, fillColor: NEUTRAL_COLOR, fillOpacity: 0.1 };

export class MiniMap {
  private map: L.Map | null = null; // built on first show, once its box has a real size
  private polygons = new Map<string, L.Polygon>();
  private highlightId: string | null = null;
  private hoverCb: ((id: string | null) => void) | null = null; // told which area the mouse is over here
  private tip: HTMLElement; // name tooltip, a sibling of the box so the box's clipping doesn't cut it off
  private bounds: L.LatLngBounds;

  // `box` is the square container element; it holds the map and is shown or hidden as a whole.
  constructor(private box: HTMLElement, private cells: CellBoundary[]) {
    this.bounds = L.latLngBounds(cells.flatMap((c) => c.corners));
    this.tip = document.createElement("div");
    this.tip.className = "minimap-tip";
    this.tip.hidden = true;
    box.parentElement!.appendChild(this.tip);
  }

  // Registers the callback that hears which area the mouse is over in this map (null when it leaves).
  onHover(callback: (id: string | null) => void) {
    this.hoverCb = callback;
  }

  // Shows or hides the overview map; when shown, it is (re)fitted to the city in case its box changed size.
  setVisible(visible: boolean) {
    this.box.hidden = !visible;
    if (!visible) {
      this.tip.hidden = true;
      return;
    }
    if (!this.map) this.build();
    this.map!.invalidateSize();
    this.map!.fitBounds(this.bounds, { animate: false, padding: [6, 6] });
  }

  // Highlights one area (null clears it), e.g. because the mouse is over it in the main map.
  setHighlight(id: string | null) {
    const previous = this.highlightId;
    this.highlightId = id;
    for (const areaId of [previous, id]) {
      if (areaId) this.polygons.get(areaId)?.setStyle(areaId === id ? HIGHLIGHT_STYLE : BASE_STYLE);
    }
  }

  // Creates the Leaflet map with every interaction switched off, the basemap and one polygon per area.
  private build() {
    const map = L.map(this.box.querySelector<HTMLElement>(".minimap-map")!, {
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
      polygon.on("mousemove", (e) => this.moveTip((e as L.LeafletMouseEvent).originalEvent));
      polygon.on("mouseout", () => {
        this.setHighlight(null);
        this.hoverCb?.(null);
        this.tip.hidden = true;
      });
    }
    this.map = map;
  }

  // Places the name tooltip next to the mouse, to its lower left (the box sits at the right edge of the map).
  private moveTip(event: MouseEvent) {
    const parent = this.box.parentElement!.getBoundingClientRect();
    const x = event.clientX - parent.left;
    const y = event.clientY - parent.top;
    this.tip.style.left = `${Math.max(4, x - this.tip.offsetWidth - 12)}px`;
    this.tip.style.top = `${y + 14}px`;
  }
}
