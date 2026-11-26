// Shared contract between "what shape are the cells" (a GridSource) and "how does
// the warp/rendering work" (gridMesh.ts, gridRender.ts). Mesh/render code only ever
// talks to this interface, so swapping the hex grid for a hand-drawn custom-area
// grid later is a matter of writing a new GridSource — no changes needed elsewhere.
export {};
