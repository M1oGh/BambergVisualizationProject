declare const L: typeof import("leaflet");
declare const turf: any;
import { KeyLocationDB, UserGuessDB } from "./api.js";

export function createMap(bounds : L.LatLngBounds) : L.Map {
    const map = L.map("map", {
    maxZoom: 17,
    zoomSnap: 0.3,
    scrollWheelZoom: true,
    doubleClickZoom: false,
    touchZoom: "center",
    boxZoom: "center" as unknown as boolean, // shift+drag zoom, if enabled (Leaflet supports "center" at runtime; @types/leaflet types it as boolean only)
    maxBounds: bounds,
    maxBoundsViscosity: 1.0,
    dragging: true,
    });

    map.fitBounds(bounds);
    map.setMinZoom(map.getZoom());


    var OpenStreetMap_CAT = L.tileLayer('https://tile.openstreetmap.bzh/ca/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, Tiles courtesy of <a href="https://www.openstreetmap.cat" target="_blank">Breton OpenStreetMap Team</a>'
    }as L.TileLayerOptions).addTo(map);

    var Stadia_AlidadeSmooth = L.tileLayer('https://tiles.stadiamaps.com/tiles/alidade_smooth/{z}/{x}/{y}{r}.{ext}', {
        attribution: '&copy; <a href="https://www.stadiamaps.com/" target="_blank">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/" target="_blank">OpenMapTiles</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        ext: 'png'} as L.TileLayerOptions);

    var Stadia_AlidadeSmoothDark = L.tileLayer('https://tiles.stadiamaps.com/tiles/alidade_smooth_dark/{z}/{x}/{y}{r}.{ext}', {
        attribution: '&copy; <a href="https://www.stadiamaps.com/" target="_blank">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/" target="_blank">OpenMapTiles</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        ext: 'png'
    } as L.TileLayerOptions);

    var tiles_maps = {
    "OSM": OpenStreetMap_CAT, "Smooth" : Stadia_AlidadeSmooth, "Smooth_Dark": Stadia_AlidadeSmoothDark, 
    };

    L.control.layers(tiles_maps).addTo(map);
    return map;
}


export function animateLines(polylines: L.Polyline[], pointIndex: number, targetLatLng: L.LatLng, duration: number) {
    const coords: L.Polyline[] = [...polylines];
    const starts : L.LatLng[] = [];
    for (let i = 0; i < polylines.length; i++) {
        let temp = coords[i].getLatLngs() as L.LatLng[];
        starts.push(temp[pointIndex]);
    }

    const lat_diffs : number[] = [];
    for (let i = 0; i < polylines.length; i++) {
        lat_diffs.push(targetLatLng.lat - starts[i].lat);
    }
    const lng_diffs : number[] = [];
    for (let i = 0; i < polylines.length; i++) {
        lng_diffs.push(targetLatLng.lng - starts[i].lng);
    }

    const original_lines: L.Polyline[] = coords.map(c => L.polyline(c.getLatLngs() as L.LatLng[]));
    const startTime = performance.now();    

    function step(now: number) {
        const t = Math.min((now - startTime) / duration, 1);
        const eased = t < 0.5 ? 2 * t * t : 1 - 2*(1-t)**2;

        for (let i = 0; i < polylines.length; i++) {
            const this_lines_points = original_lines[i].getLatLngs() as L.LatLng[]; // two points
            const new_coords = this_lines_points.map(c => 
                L.latLng(c.lat + lat_diffs[i] * eased, c.lng + lng_diffs[i] * eased)
            ); // two points also
            polylines[i].setLatLngs(new_coords);
        }
        if (t < 1) {
            requestAnimationFrame(step);
        } 
    }
    requestAnimationFrame(step);
};


export function getOuterPoints(latlngs: L.LatLng[]): L.LatLng[] {
  const points = turf.featureCollection(
    latlngs.map(ll => turf.point([ll.lng, ll.lat])) // turf uses [lng, lat], NOT [lat, lng]
  );

  const hull = turf.convex(points);

  if (!hull) return latlngs; // fewer than 3 points, or all collinear — no hull possible

  // hull.geometry.coordinates[0] is the ring of [lng, lat] pairs; convert back to L.LatLng
  return hull.geometry.coordinates[0].map(
    ([lng, lat]: [number, number]) => L.latLng(lat, lng)
  );
}

export function invertHex(hex: string): string {
  hex = hex.replace("#", "");
  const r = 255 - parseInt(hex.substring(0, 2), 16);
  const g = 255 - parseInt(hex.substring(2, 4), 16);
  const b = 255 - parseInt(hex.substring(4, 6), 16);
  const toHex = (x: number) => x.toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

export function getAvgVectorForLocation(guesses : UserGuessDB[], loc: KeyLocationDB) : {dlat: number, dlng: number} {
  let lat_sum = 0; let lng_sum = 0;
  for (let g of guesses) {
    lat_sum += g.lat - loc.lat;
    lng_sum += g.lng - loc.lng;
  }
  return { dlat: lat_sum / guesses.length, dlng: lng_sum / guesses.length }
}
