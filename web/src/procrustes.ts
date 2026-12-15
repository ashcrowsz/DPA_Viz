// Similarity Procrustes (Kabsch–Umeyama) in plain TypeScript, with every intermediate kept for display.
// Points are rows: X, Y are N×3. H = Y0ᵀ X0 = U Σ Vᵀ, R = U D Vᵀ, s = tr(DΣ)/‖X0‖², t = ȳ − s R x̄,
// aligned X̂ = (s R Xᵀ + t)ᵀ = s X Rᵀ + t.

export type V3 = [number, number, number];
export type M3 = [V3, V3, V3];

export const T = (A: M3): M3 => [[A[0][0], A[1][0], A[2][0]], [A[0][1], A[1][1], A[2][1]], [A[0][2], A[1][2], A[2][2]]];
export const mul = (A: M3, B: M3): M3 => A.map(r => [0, 1, 2].map(j => r[0] * B[0][j] + r[1] * B[1][j] + r[2] * B[2][j])) as M3;
export const mv = (A: M3, v: V3): V3 => A.map(r => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]) as V3;
export const det = (A: M3) =>
  A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1]) - A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0]) + A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0]);
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a: V3) => Math.hypot(a[0], a[1], a[2]);
export const I3 = (): M3 => [[1, 0, 0], [0, 1, 0], [0, 0, 1]];

/** Symmetric 3×3 eigen-decomposition by cyclic Jacobi rotations: returns eigenvalues (descending) and eigenvectors as columns. */
function eigSym(S: M3): {vals: V3; vecs: M3} {
  const a = S.map(r => [...r]) as M3, v = I3();
  for (let sweep = 0; sweep < 50; sweep++) {
    const off = a[0][1] ** 2 + a[0][2] ** 2 + a[1][2] ** 2;
    if (off < 1e-30 * (a[0][0] ** 2 + a[1][1] ** 2 + a[2][2] ** 2 + 1e-300)) break;
    for (const [p, q] of [[0, 1], [0, 2], [1, 2]]) {
      if (Math.abs(a[p][q]) < 1e-300) continue;
      const theta = (a[q][q] - a[p][p]) / (2 * a[p][q]);
      const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
      const c = 1 / Math.sqrt(t * t + 1), s = t * c;
      for (let k = 0; k < 3; k++) { const akp = a[k][p], akq = a[k][q]; a[k][p] = c * akp - s * akq; a[k][q] = s * akp + c * akq; }
      for (let k = 0; k < 3; k++) { const apk = a[p][k], aqk = a[q][k]; a[p][k] = c * apk - s * aqk; a[q][k] = s * apk + c * aqk; }
      for (let k = 0; k < 3; k++) { const vkp = v[k][p], vkq = v[k][q]; v[k][p] = c * vkp - s * vkq; v[k][q] = s * vkp + c * vkq; }
    }
  }
  const order = [0, 1, 2].sort((i, j) => a[j][j] - a[i][i]);
  return {vals: order.map(i => a[i][i]) as V3, vecs: [0, 1, 2].map(r => order.map(i => v[r][i])) as M3};
}

/** SVD of a 3×3 matrix: H = U diag(S) Vᵀ, singular values descending, U and V orthogonal. */
export function svd3(H: M3): {U: M3; S: V3; Vt: M3} {
  const {vals, vecs: V} = eigSym(mul(T(H), H));        // HᵀH = V Σ² Vᵀ
  const S = vals.map(x => Math.sqrt(Math.max(0, x))) as V3;
  const cols: V3[] = [0, 1, 2].map(j => [V[0][j], V[1][j], V[2][j]] as V3);
  const u: V3[] = [];
  const tol = 1e-10 * (S[0] || 1);
  for (let j = 0; j < 3; j++) {
    if (S[j] > tol) { const w = mv(H, cols[j]); u.push(w.map(x => x / S[j]) as V3); }
    else if (j === 2) u.push(cross(u[0], u[1]));
    else {  // rank ≤ 1: complete with any orthonormal vectors
      const e: V3 = Math.abs(u[0][0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
      const c = cross(u[0], e); u.push(c.map(x => x / norm(c)) as V3);
    }
  }
  const U = [0, 1, 2].map(r => [u[0][r], u[1][r], u[2][r]]) as M3;
  return {U, S, Vt: T(V)};
}

export type Step = {
  muX: V3; muY: V3; X0: V3[]; Y0: V3[]; H: M3; U: M3; S: V3; Vt: M3; detUVt: number; D: M3; R: M3;
  normX0: number; trDS: number; s: number; t: V3; Xhat: V3[]; residual: number[]; rmse: number; reflection: boolean; angle: number;
};

export function procrustes(X: V3[], Y: V3[], opts: {scale: boolean; fixReflection: boolean}): Step {
  const n = X.length, mean = (P: V3[]) => P.reduce((a, p) => [a[0] + p[0] / n, a[1] + p[1] / n, a[2] + p[2] / n] as V3, [0, 0, 0] as V3);
  const muX = mean(X), muY = mean(Y);                                         // 1. centroids
  const X0 = X.map(p => [p[0] - muX[0], p[1] - muX[1], p[2] - muX[2]] as V3);  // 2. centre
  const Y0 = Y.map(p => [p[0] - muY[0], p[1] - muY[1], p[2] - muY[2]] as V3);
  const H = [0, 1, 2].map(i => [0, 1, 2].map(j => Y0.reduce((a, y, k) => a + y[i] * X0[k][j], 0))) as M3;  // 3. H = Y0ᵀ X0
  const {U, S, Vt} = svd3(H);                                                 // 4. SVD
  const detUVt = det(mul(U, Vt));
  const reflection = detUVt < 0;
  const D = I3(); if (reflection && opts.fixReflection) D[2][2] = -1;         // 5. reflection fix
  const R = mul(mul(U, D), Vt);
  const normX0 = X0.reduce((a, p) => a + p[0] ** 2 + p[1] ** 2 + p[2] ** 2, 0);
  const trDS = S[0] * D[0][0] + S[1] * D[1][1] + S[2] * D[2][2];
  const s = opts.scale ? trDS / normX0 : 1;                                   // 6. scale
  const RmuX = mv(R, muX);
  const t: V3 = [muY[0] - s * RmuX[0], muY[1] - s * RmuX[1], muY[2] - s * RmuX[2]];  // 7. translation
  const Xhat = X.map(p => { const r = mv(R, p); return [s * r[0] + t[0], s * r[1] + t[1], s * r[2] + t[2]] as V3; });
  const residual = Xhat.map((p, i) => Math.hypot(p[0] - Y[i][0], p[1] - Y[i][1], p[2] - Y[i][2]));
  const rmse = Math.sqrt(residual.reduce((a, r) => a + r * r, 0) / n);
  const tr = R[0][0] + R[1][1] + R[2][2];
  const angle = Math.acos(Math.max(-1, Math.min(1, (tr - 1) / 2))) * 180 / Math.PI;
  return {muX, muY, X0, Y0, H, U, S, Vt, detUVt, D, R, normX0, trDS, s, t, Xhat, residual, rmse, reflection, angle};
}

/** Rotation about a unit axis by an angle in degrees (Rodrigues). */
export function axisAngle(axis: V3, deg: number): M3 {
  const n = norm(axis) || 1, [x, y, z] = axis.map(a => a / n), a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), C = 1 - c;
  return [[c + x * x * C, x * y * C - z * s, x * z * C + y * s], [y * x * C + z * s, c + y * y * C, y * z * C - x * s], [z * x * C - y * s, z * y * C + x * s, c + z * z * C]];
}

/** Repeatable Gaussian noise (mm). */
export function noise(n: number, sd: number, seed = 1): V3[] {
  let st = seed >>> 0 || 1;
  const rnd = () => { st ^= st << 13; st ^= st >>> 17; st ^= st << 5; return ((st >>> 0) + 0.5) / 4294967296; };
  const g = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(2 * Math.PI * rnd());
  return Array.from({length: n}, () => [g() * sd, g() * sd, g() * sd] as V3);
}
