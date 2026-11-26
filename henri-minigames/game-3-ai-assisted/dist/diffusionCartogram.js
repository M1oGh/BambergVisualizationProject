// Gastner–Newman diffusion cartogram, on a square n×n raster.
//
// Idea: treat the density image as a gas and let it diffuse until it is uniform. Every
// point of the plane is carried along by the gas (velocity v = -∇ρ/ρ), so regions with a
// high density are blown up and low-density ones shrink — and the whole plane, including
// the space around the regions, flows smoothly with them. Boundaries stay closed (no flux).
//
// Diffusion is solved exactly in the cosine basis (Neumann boundary): each mode just decays
// as exp(-κ² t). Points are then advected through the time-varying velocity field.
// All coordinates here are in raster cell units: x, y ∈ [0, n].
// Numerical settings of the flow. Exported so a saved submission can record exactly what produced its warp.
export const DIFFUSION = {
    t0: 0.02, // earliest time sampled; region borders move fastest right after t=0, so starting late shrinks small regions too little
    tEndFactor: 0.8, // end time = factor * n²; by then the slowest mode has decayed to ~1e-3
    steps: 50, // geometric time steps between t0 and the end time
};
// Computes where each point ends up after the density has diffused to uniform.
// `density` is n*n, indexed [x * n + y], sampled at cell centres; `points` is a flat
// [x0, y0, x1, y1, ...] array. Returns the displaced points in the same layout.
export function diffusionFlow(density, n, points, steps = DIFFUSION.steps) {
    const t0 = DIFFUSION.t0;
    const tEnd = DIFFUSION.tEndFactor * n * n;
    const ratio = Math.pow(tEnd / t0, 1 / steps);
    // Cosine basis: position-major (CM[x*n+k]) and mode-major (CT[k*n+x]) copies, so every inner loop reads contiguously.
    // SM is the x-derivative of the basis.
    const kappa = new Float64Array(n);
    const CM = new Float64Array(n * n);
    const CT = new Float64Array(n * n);
    const SM = new Float64Array(n * n);
    for (let k = 0; k < n; k++) {
        kappa[k] = (Math.PI * k) / n;
        for (let x = 0; x < n; x++) {
            const angle = kappa[k] * (x + 0.5);
            CM[x * n + k] = CT[k * n + x] = Math.cos(angle);
            SM[x * n + k] = -kappa[k] * Math.sin(angle);
        }
    }
    const spectrum = forwardDct(density, n, CT);
    // Scratch buffers reused every time step.
    const ex = new Float64Array(n);
    const ey = new Float64Array(n);
    const b = new Float64Array(n * n);
    const t1 = new Float64Array(n * n);
    const t2 = new Float64Array(n * n);
    const vx = new Float64Array(n * n);
    const vy = new Float64Array(n * n);
    // Fills vx/vy with the velocity field -∇ρ/ρ of the density diffused to time t.
    const fillVelocity = (t) => {
        for (let k = 0; k < n; k++)
            ex[k] = ey[k] = Math.exp(-kappa[k] * kappa[k] * t);
        for (let kx = 0; kx < n; kx++)
            for (let ky = 0; ky < n; ky++)
                b[kx * n + ky] = spectrum[kx * n + ky] * ex[kx] * ey[ky];
        // stage 1: collapse the y-modes (t1 with cos, t2 with the derivative basis), stored [y * n + kx]
        for (let y = 0; y < n; y++) {
            for (let kx = 0; kx < n; kx++) {
                let c = 0;
                let s = 0;
                const bo = kx * n;
                const yo = y * n;
                for (let ky = 0; ky < n; ky++) {
                    const bv = b[bo + ky];
                    c += bv * CM[yo + ky];
                    s += bv * SM[yo + ky];
                }
                t1[y * n + kx] = c;
                t2[y * n + kx] = s;
            }
        }
        // stage 2: collapse the x-modes into rho, d rho/dx, d rho/dy, then form the velocity
        for (let x = 0; x < n; x++) {
            const xo = x * n;
            for (let y = 0; y < n; y++) {
                const yo = y * n;
                let rho = 0;
                let gx = 0;
                let gy = 0;
                for (let kx = 0; kx < n; kx++) {
                    rho += CM[xo + kx] * t1[yo + kx];
                    gx += SM[xo + kx] * t1[yo + kx];
                    gy += CM[xo + kx] * t2[yo + kx];
                }
                const safe = Math.max(rho, 1e-6);
                vx[xo + y] = -gx / safe;
                vy[xo + y] = -gy / safe;
            }
        }
    };
    // Bilinear lookup of the current velocity field at (px, py).
    const sample = (px, py, out) => {
        const u = Math.min(Math.max(px - 0.5, 0), n - 1.000001);
        const w = Math.min(Math.max(py - 0.5, 0), n - 1.000001);
        const i = Math.floor(u);
        const j = Math.floor(w);
        const fu = u - i;
        const fw = w - j;
        const a = i * n + j;
        const c = a + n;
        out[0] = (1 - fu) * ((1 - fw) * vx[a] + fw * vx[a + 1]) + fu * ((1 - fw) * vx[c] + fw * vx[c + 1]);
        out[1] = (1 - fu) * ((1 - fw) * vy[a] + fw * vy[a + 1]) + fu * ((1 - fw) * vy[c] + fw * vy[c + 1]);
    };
    const count = points.length / 2;
    const pos = Float64Array.from(points);
    const v1 = [0, 0];
    const v2 = [0, 0];
    const velAtStart = new Float64Array(points.length);
    const predicted = new Float64Array(points.length);
    // Heun (improved Euler) steps between consecutive sample times; the field at each time
    // is computed once and serves as the end of one step and the start of the next.
    let t = t0;
    fillVelocity(t);
    for (let step = 0; step < steps; step++) {
        const dt = t * (ratio - 1);
        for (let p = 0; p < count; p++) {
            sample(pos[2 * p], pos[2 * p + 1], v1);
            velAtStart[2 * p] = v1[0];
            velAtStart[2 * p + 1] = v1[1];
            predicted[2 * p] = clamp(pos[2 * p] + dt * v1[0], n);
            predicted[2 * p + 1] = clamp(pos[2 * p + 1] + dt * v1[1], n);
        }
        t *= ratio;
        fillVelocity(t);
        for (let p = 0; p < count; p++) {
            sample(predicted[2 * p], predicted[2 * p + 1], v2);
            pos[2 * p] = clamp(pos[2 * p] + 0.5 * dt * (velAtStart[2 * p] + v2[0]), n);
            pos[2 * p + 1] = clamp(pos[2 * p + 1] + 0.5 * dt * (velAtStart[2 * p + 1] + v2[1]), n);
        }
    }
    return pos;
}
// Keeps a coordinate inside the raster [0, n].
function clamp(v, n) {
    return v < 0 ? 0 : v > n ? n : v;
}
// 2D DCT-II of an n*n image (indexed [x * n + y]) into [kx * n + ky], normalised so the
// cosine series with these coefficients reproduces the image exactly.
function forwardDct(f, n, CT) {
    const gt = new Float64Array(n * n); // [ky * n + x]: y-transform of each column
    for (let x = 0; x < n; x++) {
        for (let ky = 0; ky < n; ky++) {
            let sum = 0;
            for (let y = 0; y < n; y++)
                sum += f[x * n + y] * CT[ky * n + y];
            gt[ky * n + x] = sum;
        }
    }
    const out = new Float64Array(n * n);
    for (let kx = 0; kx < n; kx++) {
        const nx = kx === 0 ? 1 / n : 2 / n;
        for (let ky = 0; ky < n; ky++) {
            const ny = ky === 0 ? 1 / n : 2 / n;
            let sum = 0;
            for (let x = 0; x < n; x++)
                sum += CT[kx * n + x] * gt[ky * n + x];
            out[kx * n + ky] = sum * nx * ny;
        }
    }
    return out;
}
