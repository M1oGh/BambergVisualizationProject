// Rounded corner key — matches the vertex dedupe in gridMesh.ts, so "shares a corner" means the same in both.
function cornerKey(lat, lng) {
    return `${lat.toFixed(7)},${lng.toFixed(7)}`;
}
// Standard ray-casting point-in-polygon test on [lat, lng] corners.
function pointInPolygon(lat, lng, corners) {
    let inside = false;
    for (let i = 0, j = corners.length - 1; i < corners.length; j = i++) {
        const [latI, lngI] = corners[i];
        const [latJ, lngJ] = corners[j];
        if (lngI > lng !== lngJ > lng && lat < ((latJ - latI) * (lng - lngI)) / (lngJ - lngI) + latI)
            inside = !inside;
    }
    return inside;
}
// Builds the GridSource from a parsed GeoJSON FeatureCollection of Polygon features.
export function createAreaGridSource(geojson) {
    const cells = geojson.features.map((f, i) => {
        const ring = f.geometry.coordinates[0];
        // GeoJSON is [lng, lat] and closes the ring by repeating the first point; the mesh wants [lat, lng] without the repeat.
        const corners = ring.slice(0, -1).map(([lng, lat]) => [lat, lng]);
        return { id: String(f.properties?.id ?? i), corners, label: f.properties?.name };
    });
    const cellsAtCorner = new Map();
    for (const cell of cells) {
        for (const [lat, lng] of cell.corners) {
            const key = cornerKey(lat, lng);
            cellsAtCorner.set(key, [...(cellsAtCorner.get(key) ?? []), cell.id]);
        }
    }
    const adjacent = new Map();
    for (const cell of cells) {
        const set = new Set();
        for (const [lat, lng] of cell.corners) {
            for (const id of cellsAtCorner.get(cornerKey(lat, lng)))
                if (id !== cell.id)
                    set.add(id);
        }
        adjacent.set(cell.id, set);
    }
    return {
        cells,
        // Breadth-first walk over the corner-sharing adjacency graph.
        neighborhood(cellId, rings) {
            const seen = new Set([cellId]);
            let frontier = [cellId];
            for (let r = 0; r < rings; r++) {
                const next = [];
                for (const id of frontier) {
                    for (const n of adjacent.get(id) ?? []) {
                        if (seen.has(n))
                            continue;
                        seen.add(n);
                        next.push(n);
                    }
                }
                frontier = next;
            }
            return [...seen];
        },
        cellContaining(lat, lng) {
            for (const cell of cells)
                if (pointInPolygon(lat, lng, cell.corners))
                    return cell.id;
            return null;
        },
    };
}
