export function createHexGridSource(bounds, resolution) {
    const cellIds = h3.polygonToCells([
        [bounds.getNorth(), bounds.getWest()],
        [bounds.getNorth(), bounds.getEast()],
        [bounds.getSouth(), bounds.getEast()],
        [bounds.getSouth(), bounds.getWest()],
    ], resolution);
    const cellIdSet = new Set(cellIds);
    const cells = cellIds.map((id) => ({
        id,
        corners: h3.cellToBoundary(id),
    }));
    return {
        cells,
        neighborhood(cellId, rings) {
            return h3.gridDisk(cellId, rings).filter((id) => cellIdSet.has(id));
        },
        cellContaining(lat, lng) {
            const id = h3.latLngToCell(lat, lng, resolution);
            return cellIdSet.has(id) ? id : null;
        },
    };
}
