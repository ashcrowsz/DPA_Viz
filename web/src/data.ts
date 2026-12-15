// Data loading and shared types. Files are static JSON under /data, loaded on demand and cached.

export type Metrics = Record<string, number | null>;
export type Subject = {
  subject: string; group: 'healthy' | 'stroke'; trials: {key: string; name: string}[];
  height_m?: number; mass_kg?: number; emg?: boolean; assisted?: boolean; m?: Metrics; flags?: number;
};
export type Finding = {level: 'ok' | 'note' | 'flag'; text: string};
export type SubjectDetail = {
  metrics: Record<string, any>; findings: Finding[];
  curves: {L: Record<string, number[] | null>; R: Record<string, number[] | null>};
};
export type MetricDef = {label: string; unit: string; nd: number; sided: boolean};
export type CurveDef = {key: string; label: string; unit: string; kinetic: boolean};
export type Ref = {
  metrics: Record<string, {mean: number; sd: number; p5: number; p95: number}>;
  curves: Record<string, {mean: number[]; sd: number[]}>;
};
export type Site = {
  index: Subject[]; ref: Ref; meta: {metrics: Record<string, MetricDef>; curves: CurveDef[]};
  counts: {healthy: number; stroke: number; strides: number; clean: number};
};
export type Trial = {
  rate: number; names: string[]; segments: [number, number][]; frames: ([number, number, number] | [null, null, null])[][];
  events: {context: string; label: string; time: number}[]; first_frame: number; com?: ([number, number, number] | [null, null, null])[];
  // derived on load
  floor?: number; fs?: {L: number[]; R: number[]}; idx?: Record<string, number>;
};

const cache = new Map<string, Promise<any>>();
function get<T>(url: string): Promise<T> {
  if (!cache.has(url)) {
    cache.set(url, fetch(url).then(r => {
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      return r.json();
    }).catch(e => { cache.delete(url); throw e; }));
  }
  return cache.get(url);
}

export const loadSite = () => get<Site>('data/index.json');
export const loadSubject = (id: string) => get<SubjectDetail>(`data/subjects/${id}.json`);
export async function loadTrial(key: string): Promise<Trial> {
  const D = await get<Trial>(`data/trials/${key}.json`);
  if (D.floor === undefined) {
    const zs: number[] = [];
    D.frames.forEach(fr => fr.forEach(p => { if (p && p[2] !== null) zs.push(p[2] as number); }));
    zs.sort((a, b) => a - b);
    D.floor = zs[Math.floor(zs.length * 0.01)] ?? -950;
    const t0 = (D.first_frame - 1) / 100;
    D.fs = {L: [], R: []};
    D.events.filter(e => e.label === 'Foot Strike').forEach(e => {
      const i = Math.round((e.time - t0) * D.rate);
      if (i >= 0 && i < D.frames.length) D.fs[e.context[0] as 'L' | 'R'].push(i);
    });
    D.fs.L.sort((a, b) => a - b);
    D.fs.R.sort((a, b) => a - b);
    D.idx = Object.fromEntries(D.names.map((n, i) => [n, i]));
  }
  return D;
}

export const fmt = (v: number | null | undefined, nd: number) =>
  v === null || v === undefined || Number.isNaN(v) ? '–' : Number(v).toFixed(nd);

export function niceTicks(lo: number, hi: number): number[] {
  const span = hi - lo, step0 = Math.pow(10, Math.floor(Math.log10(span / 3)));
  const step = [1, 2, 5, 10].map(m => m * step0).find(s => span / s <= 5) ?? step0 * 10;
  const out: number[] = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) out.push(+t.toFixed(10));
  return out;
}

// Theme colours for canvas and SVG, read from Astryx tokens with fallbacks.
export function tokenColor(name: string, fallback: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}
export const SIDE = {L: 'var(--color-data-categorical-blue, #74a9ff)', R: 'var(--color-data-categorical-red, #f4907e)'};
