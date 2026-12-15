// 3D walker renderer: skeleton and filled body silhouette on a canvas, shared camera and clock.
import type {Trial} from './data';

export type Mode = 'body' | 'skeleton' | 'both';
export type Settings = {sync: boolean; follow: boolean; trail: boolean; mode: Mode; speed: number};
export const camera = {yaw: -0.6, pitch: 0.2};

type P3 = [number, number, number];
type Proj = [number, number, number, number]; // screen x, y, depth, px per mm

export class Viewer {
  cv: HTMLCanvasElement; cx: CanvasRenderingContext2D; D: Trial | null = null; zoom = 1.45;
  origin: P3 = [0, 0, 0]; colors = {L: '#74a9ff', R: '#f4907e', grid: '#1d232a', com: '#e6b450'};
  constructor(cv: HTMLCanvasElement) { this.cv = cv; this.cx = cv.getContext('2d'); }

  proj(p: any): Proj | null {
    if (!p || p[0] === null) return null;
    const o = this.origin, cy = Math.cos(camera.yaw), sy = Math.sin(camera.yaw), cp = Math.cos(camera.pitch), sp = Math.sin(camera.pitch);
    const px = p[0] - o[0], py = p[1] - o[1], z = p[2] - o[2];
    const x = px * cy - py * sy, y = px * sy + py * cy, yy = y * cp + z * sp, zz = -y * sp + z * cp;
    const s = this.zoom * Math.min(this.cv.width, this.cv.height) / 2300, d = 6000 / (6000 + yy);
    return [this.cv.width / 2 + x * s * d, this.cv.height * 0.5 - zz * s * d, yy, s * d];
  }

  frameOf(clock: number, st: Settings): number {
    const D = this.D; if (!D) return 0; const n = D.frames.length;
    if (st.sync && D.fs.R.length >= 2) {
      const ok = D.fs.R, strides = ok.length - 1, phase = (clock / 1.1) % strides, i = Math.floor(phase), u = phase - i;
      return Math.round(ok[i] + u * (ok[i + 1] - ok[i]));
    }
    return Math.min(n - 1, Math.floor(clock * D.rate) % n);
  }

  /** % of stride for this side at frame f, or null outside recorded strides. */
  phaseOf(f: number, side: 'L' | 'R'): number | null {
    const fs = this.D?.fs?.[side] ?? [];
    for (let i = 0; i + 1 < fs.length; i++) if (f >= fs[i] && f < fs[i + 1]) return 100 * (f - fs[i]) / (fs[i + 1] - fs[i]);
    return null;
  }

  line(a: P3, b: P3) {
    const p = this.proj(a), q = this.proj(b); if (!p || !q) return;
    this.cx.beginPath(); this.cx.moveTo(p[0], p[1]); this.cx.lineTo(q[0], q[1]); this.cx.stroke();
  }

  /** Draw the frame at `clock`; returns the frame index and events at that moment. */
  draw(clock: number, st: Settings): {f: number; events: string[]} {
    const cv = this.cv, cx = this.cx, dpr = devicePixelRatio || 1;
    const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
    if (!w || !h) return {f: 0, events: []};
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    cx.clearRect(0, 0, w, h);
    const D = this.D, f = D ? this.frameOf(clock, st) : 0;
    const c = D && D.com && D.com[f] && D.com[f][0] !== null ? D.com[f] as P3 : null, fz = D ? D.floor : -950;
    this.origin = st.follow && c ? [c[0], c[1], fz + 780] : [0, 0, fz + 780];
    cx.strokeStyle = this.colors.grid; cx.lineWidth = 1;
    const gx = Math.round(this.origin[0] / 500) * 500, gy = Math.round(this.origin[1] / 500) * 500;
    for (let g = -3000; g <= 3000; g += 500) this.line([gx + g, gy - 1500, fz], [gx + g, gy + 1500, fz]);
    for (let g = -1500; g <= 1500; g += 500) this.line([gx - 3000, gy + g, fz], [gx + 3000, gy + g, fz]);
    if (!D) return {f, events: []};
    const lw = 2.6 * dpr;
    if (D.com && st.trail) {
      cx.strokeStyle = 'rgba(230,180,80,0.55)'; cx.lineWidth = lw * 0.6; cx.beginPath(); let started = false;
      for (let i = 0; i <= f; i++) { const q = this.proj(D.com[i]); if (!q) continue; started ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1]); started = true; }
      cx.stroke();
    }
    this.shadow(c);
    if (st.mode !== 'skeleton') this.body(D.frames[f], st.mode === 'both' ? 0.55 : 1);
    if (st.mode !== 'body') {
      const P = D.frames[f].map(p => this.proj(p));
      const segs = D.segments.map(([a, b]) => [a, b, P[a] && P[b] ? (P[a][2] + P[b][2]) / 2 : 0]).sort((p, q) => q[2] - p[2]);
      cx.lineCap = 'round';
      for (const [a, b] of segs) {
        if (!P[a] || !P[b]) continue;
        const na = D.names[a], nb = D.names[b], side = na[0] === nb[0] ? na[0] : 'C';
        cx.strokeStyle = side === 'L' ? this.colors.L : side === 'R' ? this.colors.R : '#c8d0da';
        cx.lineWidth = st.mode === 'both' ? lw * 0.7 : lw;
        cx.beginPath(); cx.moveTo(P[a][0], P[a][1]); cx.lineTo(P[b][0], P[b][1]); cx.stroke();
      }
    }
    if (c) { const q = this.proj(c); if (q) { cx.fillStyle = this.colors.com; cx.beginPath(); cx.arc(q[0], q[1], lw * 1.7, 0, 7); cx.fill(); } }
    const t = (D.first_frame - 1) / 100 + f / D.rate;
    return {f, events: D.events.filter(e => Math.abs(e.time - t) < 0.06).map(e => `${e.context} ${e.label}`)};
  }

  shadow(c: P3 | null) {
    if (!c) return; const q = this.proj([c[0], c[1], this.D.floor]); if (!q) return;
    const cx = this.cx, r = 260 * q[3], g = cx.createRadialGradient(q[0], q[1], 0, q[0], q[1], r);
    g.addColorStop(0, 'rgba(0,0,0,0.45)'); g.addColorStop(1, 'rgba(0,0,0,0)');
    cx.save(); cx.translate(q[0], q[1]); cx.scale(1, 0.32); cx.translate(-q[0], -q[1]);
    cx.fillStyle = g; cx.beginPath(); cx.arc(q[0], q[1], r, 0, 7); cx.fill(); cx.restore();
  }

  /** Filled body: tapered capsules around estimated joint centres, torso and head, depth-sorted and shaded. */
  body(fr: any[], alpha: number) {
    const D = this.D, cx = this.cx, ok = (p: any) => p && p[0] !== null;
    const g = (n: string): P3 | null => { const p = fr[D.idx[n]]; return ok(p) ? p : null; };
    const add = (a: P3, b: P3): P3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
    const sub = (a: P3, b: P3): P3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    const mul = (a: P3, k: number): P3 => [a[0] * k, a[1] * k, a[2] * k];
    const len = (a: P3) => Math.hypot(a[0], a[1], a[2]);
    const mid = (a: P3, b: P3) => mul(add(a, b), 0.5);
    const toward = (a: P3, b: P3, mm: number) => { const d = sub(b, a), L = len(d) || 1; return add(a, mul(d, Math.min(mm, 0.4 * L) / L)); };
    const J: Record<string, P3 | null> = {};
    const LA = g('LASI'), RA = g('RASI');
    if (LA && RA) {  // hip joint centres sit inside and below the pelvis markers
      const w = sub(RA, LA), pw = len(w);
      J.LH = add(add(LA, mul(w, 0.17)), [0, 0, -0.27 * pw]); J.RH = add(sub(RA, mul(w, 0.17)), [0, 0, -0.27 * pw]);
      J.pelvis = mid(J.LH, J.RH);
    }
    for (const s of ['L', 'R']) {  // knee and ankle markers sit on the outside of the joint
      const o = s === 'L' ? 'R' : 'L', k = g(s + 'KNE'), ko = g(o + 'KNE'), a = g(s + 'ANK'), ao = g(o + 'ANK'), sh = g(s + 'SHO');
      if (k) J[s + 'K'] = ko ? toward(k, ko, 45) : k;
      if (a) J[s + 'A'] = ao ? toward(a, ao, 32) : a;
      if (sh) J[s + 'S'] = add(sh, [0, 0, -45]);
      J[s + 'E'] = g(s + 'ELB'); J[s + 'W'] = g(s + 'WRA'); J[s + 'F'] = g(s + 'FIN'); J[s + 'He'] = g(s + 'HEE'); J[s + 'T'] = g(s + 'TOE');
    }
    const c7 = g('C7'), clav = g('CLAV');
    if (c7 && clav) J.neck = add(mid(c7, clav), [0, 0, 10]);
    const hm = ['LFHD', 'RFHD', 'LBHD', 'RBHD'].map(g).filter(Boolean);
    if (hm.length >= 3) J.head = add(mul(hm.reduce(add), 1 / hm.length), [0, 0, -15]);

    type Part = {kind: 'cap' | 'torso' | 'head'; side: string; depth?: number; a?: P3; b?: P3; wa?: number; wb?: number; pts?: P3[]; r?: number;
      P?: Proj; Q?: Proj; Ps?: Proj[]};
    const parts: Part[] = [];
    const cap = (a: string, b: string, wa: number, wb: number, side: string) => { if (J[a] && J[b]) parts.push({kind: 'cap', a: J[a], b: J[b], wa, wb, side}); };
    for (const s of ['L', 'R']) {
      cap(s + 'H', s + 'K', 150, 104, s); cap(s + 'K', s + 'A', 100, 66, s); cap(s + 'He', s + 'T', 70, 52, s); cap(s + 'A', s + 'He', 70, 64, s);
      cap(s + 'S', s + 'E', 96, 78, s); cap(s + 'E', s + 'W', 76, 56, s); cap(s + 'W', s + 'F', 56, 36, s);
    }
    if (J.LS && J.RS && J.LH && J.RH) parts.push({kind: 'torso', pts: [J.LS, J.RS, J.RH, J.LH], side: 'C'});
    cap('neck', 'pelvis', 230, 250, 'C'); cap('neck', 'head', 92, 92, 'C');
    if (J.head) parts.push({kind: 'head', a: J.head, r: 105, side: 'C'});

    for (const p of parts) {
      if (p.kind === 'cap') { p.P = this.proj(p.a); p.Q = this.proj(p.b); p.depth = p.P && p.Q ? (p.P[2] + p.Q[2]) / 2 : null; }
      else if (p.kind === 'torso') { p.Ps = p.pts.map(q => this.proj(q)); p.depth = p.Ps.every(Boolean) ? p.Ps.reduce((s, q) => s + q[2], 0) / 4 : null; }
      else { p.P = this.proj(p.a); p.depth = p.P ? p.P[2] : null; }
    }
    const shown = parts.filter(p => p.depth !== null).sort((a, b) => b.depth - a.depth);
    if (!shown.length) return;
    const dmin = shown[shown.length - 1].depth, dmax = shown[0].depth;
    const base: Record<string, number[]> = {C: [204, 210, 218], L: [172, 194, 228], R: [228, 188, 180]};
    const outline = 'rgba(10,12,15,0.9)';
    cx.lineJoin = 'round';
    for (const p of shown) {
      const shade = 0.62 + 0.38 * (dmax > dmin ? (dmax - p.depth) / (dmax - dmin) : 1);  // nearer parts lighter
      const fill = `rgba(${base[p.side].map(x => Math.round(x * shade)).join(',')},${alpha})`;
      if (p.kind === 'torso') {
        cx.beginPath(); p.Ps.forEach((q, i) => i ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1])); cx.closePath();
        const k = p.Ps[0][3]; cx.lineWidth = 120 * k + 3; cx.strokeStyle = outline; cx.stroke();
        cx.lineWidth = 120 * k; cx.strokeStyle = fill; cx.stroke(); cx.fillStyle = fill; cx.fill();
        continue;
      }
      cx.beginPath();
      if (p.kind === 'cap') {
        const [x1, y1, , k1] = p.P, [x2, y2, , k2] = p.Q, ra = p.wa / 2 * k1, rb = p.wb / 2 * k2, ang = Math.atan2(y2 - y1, x2 - x1);
        cx.arc(x1, y1, ra, ang + Math.PI / 2, ang + 1.5 * Math.PI); cx.arc(x2, y2, rb, ang - Math.PI / 2, ang + Math.PI / 2); cx.closePath();
      } else {
        cx.ellipse(p.P[0], p.P[1], p.r * p.P[3] * 0.86, p.r * p.P[3], 0, 0, 7);
      }
      cx.lineWidth = 1.5 * (devicePixelRatio || 1); cx.strokeStyle = outline; cx.stroke(); cx.fillStyle = fill; cx.fill();
    }
  }
}
