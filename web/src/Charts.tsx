// SVG charts: gait curve with healthy band and a live cursor, and the z-position bar.
import {useEffect, useMemo, useRef} from 'react';
import {niceTicks, SIDE, type CurveDef, type Ref, type SubjectDetail} from './data';

export type Cursors = Set<(ph: {L: number | null; R: number | null}) => void>;

const AXIS = 'var(--color-text-secondary, #8d96a2)';
const GRID = 'var(--color-border, #23292f)';

export function CurveChart({def, detail, refCurves, cursors}: {def: CurveDef; detail: SubjectDetail; refCurves: Ref['curves']; cursors: Cursors}) {
  const W = 240, H = 120, pl = 28, pb = 14, pt = 4, pr = 4;
  const R = refCurves[def.key], L = detail.curves.L?.[def.key], Rt = detail.curves.R?.[def.key];
  const geo = useMemo(() => {
    const all: number[] = [];
    if (R) R.mean.forEach((m, i) => all.push(m - R.sd[i], m + R.sd[i]));
    [L, Rt].forEach(a => a && a.forEach(x => all.push(x)));
    if (!all.length) return null;
    let lo = Math.min(...all), hi = Math.max(...all); const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad;
    const X = (i: number) => pl + i / 100 * (W - pl - pr), Y = (y: number) => pt + (hi - y) / (hi - lo) * (H - pt - pb);
    const path = (a: number[]) => a.map((y, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(y).toFixed(1)}`).join('');
    const band = R ? path(R.mean.map((m, i) => m + R.sd[i])) + 'L' +
      R.mean.map((m, i) => m - R.sd[i]).reverse().map((y, j) => `${X(100 - j).toFixed(1)},${Y(y).toFixed(1)}`).join('L') + 'Z' : null;
    return {X, Y, path, band, ticks: niceTicks(lo, hi)};
  }, [R, L, Rt]);
  const lRef = useRef<SVGLineElement>(null), rRef = useRef<SVGLineElement>(null);
  useEffect(() => {
    if (!geo) return;
    const f = (ph: {L: number | null; R: number | null}) => {
      for (const [el, v] of [[lRef.current, ph.L], [rRef.current, ph.R]] as const) {
        if (!el) continue;
        if (v === null) el.setAttribute('opacity', '0');
        else { const x = String(geo.X(v)); el.setAttribute('x1', x); el.setAttribute('x2', x); el.setAttribute('opacity', '0.9'); }
      }
    };
    cursors.add(f);
    return () => { cursors.delete(f); };
  }, [geo, cursors]);
  if (!geo) return <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={116} role="img" aria-label={`${def.label}: no data`}>
    <text x={W / 2} y={H / 2} fill={AXIS} fontSize={10} textAnchor="middle">no data</text></svg>;
  const {X, Y, path, band, ticks} = geo;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={116} preserveAspectRatio="none" role="img" aria-label={`${def.label} over the stride`}>
      {ticks.map(t => <g key={t}><line x1={pl} x2={W - pr} y1={Y(t)} y2={Y(t)} stroke={GRID} />
        <text x={pl - 3} y={Y(t) + 3} fill={AXIS} fontSize={8} textAnchor="end">{+t.toFixed(2)}</text></g>)}
      {[0, 50, 100].map(p => <text key={p} x={X(p)} y={H - 3} fill={AXIS} fontSize={8} textAnchor="middle">{p}%</text>)}
      {band && <path d={band} fill="var(--color-text-secondary, #8d96a2)" opacity={0.18} />}
      {R && <path d={path(R.mean)} fill="none" stroke={AXIS} strokeWidth={1} strokeDasharray="2 2" />}
      {L && <path d={path(L)} fill="none" stroke={SIDE.L} strokeWidth={1.7} />}
      {Rt && <path d={path(Rt)} fill="none" stroke={SIDE.R} strokeWidth={1.7} />}
      <line ref={lRef} y1={pt} y2={H - pb} stroke={SIDE.L} strokeDasharray="3 2" opacity={0} />
      <line ref={rRef} y1={pt} y2={H - pb} stroke={SIDE.R} strokeDasharray="3 2" opacity={0} />
    </svg>
  );
}

/** Where values sit in the healthy group, from 3 SD below to 3 SD above the mean. */
export function ZBar({marks}: {marks: {z: number; color: string; title: string}[]}) {
  const W = 120, X = (z: number) => (Math.max(-3, Math.min(3, z)) + 3) / 6 * W;
  return (
    <svg viewBox={`0 0 ${W} 14`} width={W} height={14} role="img" aria-label={marks.map(m => m.title).join('; ')}>
      <rect x={0} y={4} width={W} height={6} rx={3} fill="var(--color-background-muted, #1d2229)" />
      <rect x={0} y={4} width={X(-2)} height={6} rx={3} fill="var(--color-data-categorical-red, #f4907e)" opacity={0.25} />
      <rect x={X(2)} y={4} width={W - X(2)} height={6} rx={3} fill="var(--color-data-categorical-red, #f4907e)" opacity={0.25} />
      <line x1={W / 2} x2={W / 2} y1={2} y2={12} stroke="var(--color-text-secondary, #8d96a2)" />
      {marks.map((m, i) => <rect key={i} x={X(m.z) - 2} y={1} width={4} height={12} rx={2} fill={m.color}><title>{m.title}</title></rect>)}
    </svg>
  );
}
