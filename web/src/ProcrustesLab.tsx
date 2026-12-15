// Interactive Procrustes lab: pick two skeletons or a test case, and watch every step of the alignment update live.
import {useEffect, useMemo, useRef, useState, type ReactNode} from 'react';
import {VStack} from '@astryxdesign/core/VStack';
import {HStack} from '@astryxdesign/core/HStack';
import {StackItem} from '@astryxdesign/core/Stack';
import {Grid} from '@astryxdesign/core/Grid';
import {Card} from '@astryxdesign/core/Card';
import {Heading} from '@astryxdesign/core/Heading';
import {Text} from '@astryxdesign/core/Text';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Slider} from '@astryxdesign/core/Slider';
import {Selector} from '@astryxdesign/core/Selector';
import {CheckboxInput} from '@astryxdesign/core/CheckboxInput';
import {Divider} from '@astryxdesign/core/Divider';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {loadTrial, SIDE, tokenColor, type Site, type Trial} from './data';
import {axisAngle, mv, noise, procrustes, type M3, type Step, type V3} from './procrustes';

type Case = 'known' | 'mirror' | 'people' | 'trials';
type View = 'before' | 'centred' | 'after';
const SETS: Record<string, string[] | null> = {
  all: null,
  trunk: ['C7', 'T10', 'CLAV', 'STRN', 'LSHO', 'RSHO', 'LASI', 'RASI'],
  legs: ['LASI', 'RASI', 'LTHI', 'RTHI', 'LKNE', 'RKNE', 'LTIB', 'RTIB', 'LANK', 'RANK', 'LHEE', 'RHEE', 'LTOE', 'RTOE'],
  arms: ['LSHO', 'RSHO', 'LELB', 'RELB', 'LWRA', 'RWRA', 'LFIN', 'RFIN', 'C7', 'CLAV'],
};
const CASES: Record<Case, string> = {
  known: 'Y is X moved by a transform you choose. The method must recover it.',
  mirror: 'X is a mirror image of Y. U Vᵀ is then a reflection (det = −1), which the D matrix corrects.',
  people: 'Two different people at the same % of their stride.',
  trials: 'The same person in two different walking trials: the baseline for "same shape".',
};

/** Marker positions at a given % of the first right stride. */
function pose(D: Trial, pct: number): Record<string, V3> {
  const fs = D.fs.R;
  const f = fs.length >= 2 ? Math.round(fs[0] + pct / 100 * (fs[1] - fs[0])) : Math.round(pct / 100 * (D.frames.length - 1));
  const out: Record<string, V3> = {};
  D.names.forEach((n, i) => { const p = D.frames[f][i]; if (p && p[0] !== null) out[n] = p as V3; });
  return out;
}

export function ProcrustesLab({site}: {site: Site}) {
  const [kase, setKase] = useState<Case>('people');
  const [a, setA] = useState('TVC03'), [b, setB] = useState('SUBJ001');
  const [ta, setTa] = useState(0), [tb, setTb] = useState(1);
  const [pct, setPct] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [set, setSet] = useState('all');
  const [scale, setScale] = useState(true), [fix, setFix] = useState(true);
  const [ang, setAng] = useState(60), [axis, setAxis] = useState('z'), [ks, setKs] = useState(1.3), [tx, setTx] = useState(400), [sd, setSd] = useState(0);
  const [mirrorAxis, setMirrorAxis] = useState('x');
  const [view, setView] = useState<View>('after');
  const [DA, setDA] = useState<Trial | null>(null), [DB, setDB] = useState<Trial | null>(null);

  const sa = site.index.find(s => s.subject === a), sb = site.index.find(s => s.subject === b);
  const keyA = sa.trials[Math.min(ta, sa.trials.length - 1)].key;
  const keyB = kase === 'trials' ? sa.trials[Math.min(tb, sa.trials.length - 1)].key : sb.trials[0].key;
  useEffect(() => { loadTrial(keyA).then(setDA); }, [keyA]);
  useEffect(() => { loadTrial(keyB).then(setDB); }, [keyB]);

  useEffect(() => {  // play through the stride
    if (!playing) return;
    let raf = 0, last = 0;
    const step = (ts: number) => { if (last) setPct(p => (p + (ts - last) / 30) % 100); last = ts; raf = requestAnimationFrame(step); };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [playing]);

  const data = useMemo(() => {
    if (!DA || (!DB && (kase === 'people' || kase === 'trials'))) return null;
    const pa = pose(DA, pct);
    let names = DA.names.filter(n => pa[n] && (!SETS[set] || SETS[set].includes(n)));
    let X: V3[], Y: V3[], truth: {R: M3; s: number; t: V3} | null = null;
    if (kase === 'known' || kase === 'mirror') {
      X = names.map(n => pa[n]);
      if (kase === 'known') {
        const R = axisAngle(axis === 'x' ? [1, 0, 0] : axis === 'y' ? [0, 1, 0] : axis === 'z' ? [0, 0, 1] : [1, 1, 1], ang);
        const t: V3 = [tx, tx / 2, -tx / 3], nz = noise(X.length, sd, 7);
        Y = X.map((p, i) => { const r = mv(R, p); return [ks * r[0] + t[0] + nz[i][0], ks * r[1] + t[1] + nz[i][1], ks * r[2] + t[2] + nz[i][2]] as V3; });
        truth = {R, s: ks, t};
      } else {
        const k = mirrorAxis === 'x' ? 0 : mirrorAxis === 'y' ? 1 : 2;
        Y = X; X = X.map(p => { const q = [...p] as V3; q[k] = -q[k]; return q; });
      }
    } else {
      const pb = pose(DB, pct);
      names = names.filter(n => pb[n]);
      X = names.map(n => pa[n]); Y = names.map(n => pb[n]);
    }
    if (names.length < 3) return null;
    return {names, X, Y, truth, step: procrustes(X, Y, {scale, fixReflection: fix})};
  }, [DA, DB, kase, pct, set, scale, fix, ang, axis, ks, tx, sd, mirrorAxis]);

  const people = site.index.map(s => ({value: s.subject, label: `${s.subject} (${s.group === 'stroke' ? 'stroke' : 'healthy'})`}));
  const trialOpts = (s: typeof sa) => s.trials.map((t, i) => ({value: String(i), label: t.name.replace('.c3d', '')}));

  return (
    <VStack isScrollable height="100%">
      <VStack padding={6} gap={6}>
        <VStack gap={2} maxWidth={900}>
          <Heading level={1} type="display-3">Procrustes lab: aligning two skeletons</Heading>
          <Text color="secondary" type="large" textWrap="pretty">
            Find the scale s, rotation R and translation t that best place skeleton X onto skeleton Y: min Σ‖yᵢ − (s R xᵢ + t)‖².
            Change any input and every step below is recomputed: centroids, centring, the cross-covariance H = Y₀ᵀX₀, its SVD H = UΣVᵀ,
            the rotation R = U D Vᵀ, the scale s = tr(DΣ)/‖X₀‖², the translation t = ȳ − s R x̄, and the aligned X̂ = (s R Xᵀ + t)ᵀ.
          </Text>
        </VStack>

        <HStack gap={6} wrap="wrap" vAlign="start">
          <VStack gap={4} width={330}>
            <Card padding={4}>
              <VStack gap={4}>
                <Heading level={3}>Case</Heading>
                <SegmentedControl label="Case" size="sm" layout="fill" value={kase} onChange={v => setKase(v as Case)}>
                  <SegmentedControlItem value="known" label="Known" />
                  <SegmentedControlItem value="mirror" label="Mirror" />
                  <SegmentedControlItem value="people" label="2 people" />
                  <SegmentedControlItem value="trials" label="2 trials" />
                </SegmentedControl>
                <Text type="supporting" size="sm">{CASES[kase]}</Text>
                <Divider />
                <Selector label={kase === 'people' ? 'X: source person' : 'Person'} size="sm" hasSearch options={people} value={a} onChange={v => { if (v) { setA(v); setTa(0); setTb(1); } }} />
                <Selector label={kase === 'trials' ? 'X: trial' : 'Trial'} size="sm" options={trialOpts(sa)} value={String(ta)} onChange={v => v && setTa(+v)} />
                {kase === 'people' && <Selector label="Y: target person" size="sm" hasSearch options={people} value={b} onChange={v => v && setB(v)} />}
                {kase === 'trials' && <Selector label="Y: trial" size="sm" options={trialOpts(sa)} value={String(tb)} onChange={v => v && setTb(+v)} />}
                {kase === 'known' && <>
                  <Selector label="Rotation axis" size="sm" value={axis} onChange={v => v && setAxis(v)}
                    options={[{value: 'x', label: 'x'}, {value: 'y', label: 'y'}, {value: 'z', label: 'z (vertical)'}, {value: 'xyz', label: 'diagonal (1,1,1)'}]} />
                  <Slider label="Rotation angle" min={-180} max={180} step={1} value={ang} onChange={(v: number) => setAng(v)} valueDisplay="text" formatValue={v => `${v}°`} />
                  <Slider label="Scale" min={0.3} max={3} step={0.01} value={ks} onChange={(v: number) => setKs(v)} valueDisplay="text" formatValue={v => v.toFixed(2)} />
                  <Slider label="Translation" min={-2000} max={2000} step={10} value={tx} onChange={(v: number) => setTx(v)} valueDisplay="text" formatValue={v => `${v} mm`} />
                  <Slider label="Noise on Y" min={0} max={100} step={1} value={sd} onChange={(v: number) => setSd(v)} valueDisplay="text" formatValue={v => `${v} mm SD`} />
                </>}
                {kase === 'mirror' && <Selector label="Mirror across" size="sm" value={mirrorAxis} onChange={v => v && setMirrorAxis(v)}
                  options={[{value: 'x', label: 'x = 0 plane'}, {value: 'y', label: 'y = 0 plane'}, {value: 'z', label: 'z = 0 plane'}]} />}
              </VStack>
            </Card>
            <Card padding={4}>
              <VStack gap={4}>
                <Heading level={3}>Method</Heading>
                <Selector label="Markers used" size="sm" value={set} onChange={v => v && setSet(v)}
                  options={[{value: 'all', label: 'Whole body'}, {value: 'trunk', label: 'Trunk and pelvis'}, {value: 'legs', label: 'Legs'}, {value: 'arms', label: 'Arms and shoulders'}]} />
                <CheckboxInput label="Estimate scale s" description="Off: s = 1, a rigid fit" value={scale} onChange={setScale} />
                <CheckboxInput label="Correct reflections (D)" description="Off: R = U Vᵀ even when det = −1" value={fix} onChange={setFix} />
                <Divider />
                <HStack gap={3} vAlign="center">
                  <Button label={playing ? 'Pause' : 'Play stride'} variant="secondary" size="sm" onClick={() => setPlaying(p => !p)} />
                  <StackItem size="fill">
                    <Slider label="% of stride" min={0} max={100} step={1} value={Math.round(pct)} onChange={(v: number) => { setPlaying(false); setPct(v); }}
                      valueDisplay="text" formatValue={v => `${v}%`} />
                  </StackItem>
                </HStack>
              </VStack>
            </Card>
          </VStack>

          <StackItem size="fill" style={{minWidth: 360}}>
            <VStack gap={3}>
              <HStack gap={3} wrap="wrap" vAlign="center">
                <SegmentedControl label="3D view" size="sm" value={view} onChange={v => setView(v as View)}>
                  <SegmentedControlItem value="before" label="1. Before" />
                  <SegmentedControlItem value="centred" label="2. Centred" />
                  <SegmentedControlItem value="after" label="3. Aligned" />
                </SegmentedControl>
                <Text type="supporting" size="sm"><span style={{color: SIDE.R}}>━ X (source)</span> · <span style={{color: SIDE.L}}>━ Y (target)</span> · ✕ centroids · grey lines: residuals</Text>
              </HStack>
              <Card padding={0}>{data ? <Scene3D data={data} view={view} DA={DA} /> : <VStack padding={6}><Text type="supporting">Loading…</Text></VStack>}</Card>
              {data && <Summary step={data.step} truth={data.truth} n={data.names.length} kase={kase} fix={fix} />}
            </VStack>
          </StackItem>
        </HStack>

        {data && <Steps data={data} />}
      </VStack>
    </VStack>
  );
}

// ---------------------------------------------------------------- summary

function Summary({step: S, truth, n, kase, fix}: {step: Step; truth: {R: M3; s: number; t: V3} | null; n: number; kase: Case; fix: boolean}) {
  const Item = ({k, v, hint}: {k: string; v: string; hint?: string}) => (
    <VStack gap={0.5}><Text type="supporting" size="sm">{k}</Text><Text size="lg" weight="semibold" hasTabularNumbers>{v}</Text>{hint && <Text type="supporting" size="sm">{hint}</Text>}</VStack>
  );
  const err = truth ? Math.max(...truth.R.flatMap((r, i) => r.map((x, j) => Math.abs(x - S.R[i][j])))) : 0;
  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack gap={6} wrap="wrap">
          <Item k="Markers N" v={String(n)} />
          <Item k="Scale s" v={S.s.toFixed(4)} hint={truth ? `true ${truth.s.toFixed(4)}` : undefined} />
          <Item k="Rotation angle" v={S.reflection && !fix ? 'not a rotation' : `${S.angle.toFixed(1)}°`} />
          <Item k="Translation t (mm)" v={S.t.map(x => x.toFixed(0)).join(', ')} hint={truth ? `true ${truth.t.map(x => x.toFixed(0)).join(', ')}` : undefined} />
          <Item k="RMSE after alignment" v={`${S.rmse.toFixed(S.rmse < 1 ? 6 : 1)} mm`} />
          <Item k="det(U Vᵀ)" v={S.detUVt.toFixed(3)} />
        </HStack>
        <HStack gap={2} wrap="wrap">
          {S.reflection ? <Badge variant={fix ? 'warning' : 'error'} label={fix ? 'Reflection detected and corrected (D = diag(1, 1, −1))' : 'Reflection: R is a mirror, not a rotation'} />
            : <Badge variant="success" label="Proper rotation: det(U Vᵀ) = +1, D = I" />}
          {truth && <Badge variant={err < 1e-6 ? 'success' : 'warning'} label={`max |R − R_true| = ${err.toExponential(1)}`} />}
          {kase === 'mirror' && S.reflection && !fix && <Badge variant="info" label="Tick 'Correct reflections' to force a real rotation" />}
        </HStack>
      </VStack>
    </Card>
  );
}

// ---------------------------------------------------------------- steps

const f = (x: number) => {
  const a = Math.abs(x);
  return a !== 0 && (a < 1e-3 || a >= 1e5) ? x.toExponential(2) : x.toFixed(a >= 100 ? 0 : a >= 1 ? 2 : 3);
};

function Mat({rows, label, cols = 3, max = 6}: {rows: number[][]; label?: string; cols?: number; max?: number}) {
  const shown = rows.slice(0, max);
  return (
    <VStack gap={1}>
      {label && <Text type="supporting" size="sm">{label}</Text>}
      <HStack gap={1} vAlign="stretch">
        <Text type="code" color="secondary">[</Text>
        <Grid columns={cols} columnGap={3} rowGap={0.5}>
          {shown.flatMap((r, i) => r.map((x, j) => <Text key={`${i}-${j}`} type="code" size="sm" hasTabularNumbers justify="end">{f(x)}</Text>))}
        </Grid>
        <Text type="code" color="secondary">]</Text>
      </HStack>
      {rows.length > max && <Text type="supporting" size="sm">… {rows.length - max} more rows</Text>}
    </VStack>
  );
}

function StepCard({n, title, formula, children}: {n: number; title: string; formula: string; children: ReactNode}) {
  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack gap={2} vAlign="center"><Badge variant="neutral" label={String(n)} /><Heading level={3}>{title}</Heading></HStack>
        <Text type="code" size="sm" color="secondary">{formula}</Text>
        {children}
      </VStack>
    </Card>
  );
}

function Steps({data}: {data: {names: string[]; X: V3[]; Y: V3[]; step: Step}}) {
  const S = data.step;
  const diag = (v: V3) => [[v[0], 0, 0], [0, v[1], 0], [0, 0, v[2]]];
  return (
    <VStack gap={3}>
      <Heading level={2}>Every step, live</Heading>
      <Grid columns={{minWidth: 340, repeat: 'fill'}} gap={4}>
        <StepCard n={0} title="Inputs X and Y" formula={`X, Y: N × 3 (N = ${data.names.length}), one marker per row, in mm`}>
          <HStack gap={4} wrap="wrap"><Mat rows={data.X} label="X (source)" max={5} /><Mat rows={data.Y} label="Y (target)" max={5} /></HStack>
          <Text type="supporting" size="sm">Rows: {data.names.slice(0, 5).join(', ')}…</Text>
        </StepCard>
        <StepCard n={1} title="Centroids" formula="x̄ = (1/N) Σ xᵢ    ȳ = (1/N) Σ yᵢ">
          <HStack gap={4} wrap="wrap"><Mat rows={[S.muX]} label="x̄" /><Mat rows={[S.muY]} label="ȳ" /></HStack>
        </StepCard>
        <StepCard n={2} title="Centre" formula="X₀ = X − x̄    Y₀ = Y − ȳ">
          <HStack gap={4} wrap="wrap"><Mat rows={S.X0} label="X₀" max={5} /><Mat rows={S.Y0} label="Y₀" max={5} /></HStack>
          <Text type="supporting" size="sm">‖X₀‖²_F = {f(S.normX0)} mm²</Text>
        </StepCard>
        <StepCard n={3} title="Cross-covariance" formula="H = Y₀ᵀ X₀   (3 × 3)">
          <Mat rows={S.H} label="H" />
        </StepCard>
        <StepCard n={4} title="Singular value decomposition" formula="H = U Σ Vᵀ">
          <HStack gap={4} wrap="wrap"><Mat rows={S.U} label="U" /><Mat rows={diag(S.S)} label="Σ" /><Mat rows={S.Vt} label="Vᵀ" /></HStack>
          <Text type="supporting" size="sm">σ₁ ≥ σ₂ ≥ σ₃ = {S.S.map(f).join(', ')}. U and V are orthogonal; the signs of their columns can flip in pairs without changing R.</Text>
        </StepCard>
        <StepCard n={5} title="Rotation, with the reflection check" formula="det(U Vᵀ) < 0 → D = diag(1, 1, −1);   R = U D Vᵀ">
          <HStack gap={4} wrap="wrap"><Mat rows={S.D} label="D" /><Mat rows={S.R} label="R" /></HStack>
          <Text type="supporting" size="sm">det(U Vᵀ) = {S.detUVt.toFixed(4)} · det(R) = {(S.R[0][0] * (S.R[1][1] * S.R[2][2] - S.R[1][2] * S.R[2][1]) - S.R[0][1] * (S.R[1][0] * S.R[2][2] - S.R[1][2] * S.R[2][0]) + S.R[0][2] * (S.R[1][0] * S.R[2][1] - S.R[1][1] * S.R[2][0])).toFixed(4)} · {S.reflection && S.D[2][2] === 1 ? 'R is a reflection, so it has no rotation angle' : `angle ${S.angle.toFixed(2)}°`}</Text>
        </StepCard>
        <StepCard n={6} title="Scale" formula="s = tr(D Σ) / ‖X₀‖²_F">
          <Text type="code" size="sm" hasTabularNumbers>{f(S.trDS)} / {f(S.normX0)} = {S.s.toFixed(5)}</Text>
        </StepCard>
        <StepCard n={7} title="Translation" formula="t = ȳ − s R x̄">
          <Mat rows={[S.t]} label="t (mm)" />
        </StepCard>
        <StepCard n={8} title="Aligned X and residuals" formula="X̂ = (s R Xᵀ + t)ᵀ = s X Rᵀ + t;   eᵢ = ‖ŷᵢ − yᵢ‖">
          <Mat rows={S.Xhat} label="X̂" max={4} />
          <Residuals names={data.names} res={S.residual} rmse={S.rmse} />
        </StepCard>
      </Grid>
    </VStack>
  );
}

function Residuals({names, res, rmse}: {names: string[]; res: number[]; rmse: number}) {
  const order = res.map((r, i) => i).sort((i, j) => res[j] - res[i]).slice(0, 12);
  const mx = Math.max(...res, 1e-9), W = 300, rh = 13;
  return (
    <svg viewBox={`0 0 ${W} ${order.length * rh + 16}`} width="100%" role="img" aria-label="Residual per marker">
      {order.map((i, k) => <g key={i}>
        <text x={0} y={k * rh + 10} fontSize={9} fill="var(--color-text-secondary)">{names[i]}</text>
        <rect x={40} y={k * rh + 2} height={9} rx={2} width={Math.max(0.5, res[i] / mx * (W - 100))} fill="var(--color-text-secondary)" opacity={0.6} />
        <text x={44 + res[i] / mx * (W - 100)} y={k * rh + 10} fontSize={9} fill="var(--color-text-primary)">{f(res[i])} mm</text>
      </g>)}
      <text x={0} y={order.length * rh + 13} fontSize={9} fill="var(--color-text-secondary)">largest {order.length} of {res.length} · RMSE {f(rmse)} mm</text>
    </svg>
  );
}

// ---------------------------------------------------------------- 3D scene

const cam = {yaw: -0.7, pitch: 0.25};

function Scene3D({data, view, DA}: {data: {names: string[]; X: V3[]; Y: V3[]; step: Step}; view: View; DA: Trial}) {
  const cv = useRef<HTMLCanvasElement>(null);
  const [, force] = useState(0);
  useEffect(() => {
    const c = cv.current; let drag: number[] | null = null;
    const down = (e: PointerEvent) => { drag = [e.clientX, e.clientY, cam.yaw, cam.pitch]; c.setPointerCapture(e.pointerId); };
    const up = () => { drag = null; };
    const move = (e: PointerEvent) => { if (!drag) return; cam.yaw = drag[2] + (e.clientX - drag[0]) * 0.01; cam.pitch = Math.max(-1.4, Math.min(1.4, drag[3] + (e.clientY - drag[1]) * 0.01)); force(x => x + 1); };
    c.addEventListener('pointerdown', down); c.addEventListener('pointerup', up); c.addEventListener('pointermove', move);
    const ro = new ResizeObserver(() => force(x => x + 1)); ro.observe(c);
    return () => { c.removeEventListener('pointerdown', down); c.removeEventListener('pointerup', up); c.removeEventListener('pointermove', move); ro.disconnect(); };
  }, []);

  useEffect(() => {
    const c = cv.current, ctx = c.getContext('2d'), dpr = devicePixelRatio || 1;
    const w = Math.round(c.clientWidth * dpr), h = Math.round(c.clientHeight * dpr);
    if (!w || !h) return;
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    ctx.clearRect(0, 0, w, h);
    const S = data.step;
    const A = view === 'before' ? data.X : view === 'centred' ? S.X0 : S.Xhat;
    const B = view === 'centred' ? S.Y0 : data.Y;
    const all = [...A, ...B];
    const lo = [0, 1, 2].map(k => Math.min(...all.map(p => p[k]))), hi = [0, 1, 2].map(k => Math.max(...all.map(p => p[k])));
    const mid = lo.map((l, k) => (l + hi[k]) / 2), span = Math.max(...hi.map((x, k) => x - lo[k]), 1);
    const sc = Math.min(w, h) * 0.8 / span;
    const P = (p: V3 | number[]) => {
      const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
      const x0 = p[0] - mid[0], y0 = p[1] - mid[1], z0 = p[2] - mid[2];
      const x = x0 * cy - y0 * sy, y = x0 * sy + y0 * cy, zz = -y * sp + z0 * cp;
      return [w / 2 + x * sc, h / 2 - zz * sc];
    };
    // axes at the origin of the current frame
    const o = view === 'centred' ? [0, 0, 0] : mid, L = span * 0.15;
    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach((e, k) => {
      const a = P(o), b = P([o[0] + e[0] * L, o[1] + e[1] * L, o[2] + e[2] * L]);
      ctx.strokeStyle = ['#d9775e', '#5fb38a', '#6f9fe0'][k]; ctx.lineWidth = dpr; ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      ctx.fillStyle = ctx.strokeStyle; ctx.font = `${11 * dpr}px sans-serif`; ctx.fillText('xyz'[k], b[0] + 3, b[1]);
    });
    const idx = Object.fromEntries(data.names.map((n, i) => [n, i]));
    const segs = DA.segments.map(([i, j]) => [DA.names[i], DA.names[j]]).filter(([m, n]) => m in idx && n in idx);
    const sk = (Q: V3[], col: string, alpha: number) => {
      ctx.globalAlpha = alpha; ctx.strokeStyle = col; ctx.lineWidth = 2.2 * dpr; ctx.lineCap = 'round';
      for (const [m, n] of segs) { const a = P(Q[idx[m]]), b = P(Q[idx[n]]); ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); }
      ctx.fillStyle = col; Q.forEach(q => { const a = P(q); ctx.beginPath(); ctx.arc(a[0], a[1], 2.4 * dpr, 0, 7); ctx.fill(); });
      ctx.globalAlpha = 1;
    };
    const colX = tokenColor('--color-data-categorical-red', '#f4907e'), colY = tokenColor('--color-data-categorical-blue', '#74a9ff');
    if (view === 'after') {  // residual lines
      ctx.strokeStyle = 'rgba(160,170,180,0.6)'; ctx.lineWidth = dpr;
      A.forEach((p, i) => { const a = P(p), b = P(B[i]); ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); });
    }
    sk(B, colY, 0.85); sk(A, colX, 0.95);
    const cross = (p: V3 | number[], col: string) => { const a = P(p), r = 7 * dpr; ctx.strokeStyle = col; ctx.lineWidth = 2.5 * dpr;
      ctx.beginPath(); ctx.moveTo(a[0] - r, a[1] - r); ctx.lineTo(a[0] + r, a[1] + r); ctx.moveTo(a[0] + r, a[1] - r); ctx.lineTo(a[0] - r, a[1] + r); ctx.stroke(); };
    const mA = view === 'before' ? S.muX : view === 'centred' ? [0, 0, 0] : S.muY, mB = view === 'centred' ? [0, 0, 0] : S.muY;
    cross(mA, colX); cross(mB, colY);
  });

  return <canvas ref={cv} aria-label="3D view of the two skeletons. Drag to rotate."
    style={{display: 'block', width: '100%', height: 420, cursor: 'grab', touchAction: 'none'}} />;
}
