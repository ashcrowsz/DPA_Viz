import {useEffect, useMemo, useState} from 'react';
import {AppShell} from '@astryxdesign/core/AppShell';
import {TopNav, TopNavHeading, TopNavItem} from '@astryxdesign/core/TopNav';
import {VStack} from '@astryxdesign/core/VStack';
import {HStack} from '@astryxdesign/core/HStack';
import {StackItem} from '@astryxdesign/core/Stack';
import {Grid} from '@astryxdesign/core/Grid';
import {Card} from '@astryxdesign/core/Card';
import {Button} from '@astryxdesign/core/Button';
import {Slider} from '@astryxdesign/core/Slider';
import {Text} from '@astryxdesign/core/Text';
import {Heading} from '@astryxdesign/core/Heading';
import {Link} from '@astryxdesign/core/Link';
import {Popover} from '@astryxdesign/core/Popover';
import {Selector} from '@astryxdesign/core/Selector';
import {CheckboxInput} from '@astryxdesign/core/CheckboxInput';
import {Divider} from '@astryxdesign/core/Divider';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {fmt, loadSite, niceTicks, type Site} from './data';
import {player} from './player';
import {Panel, type Order} from './Panel';
import {Guide} from './Guide';
import {ProcrustesLab} from './ProcrustesLab';
import {TpAcp} from './TpAcp';
import type {Mode} from './engine';

type Page = 'compare' | 'population' | 'procrustes' | 'acp' | 'guide';
const PAPER = 'https://doi.org/10.1038/s41597-023-02767-y';

export function App() {
  const [site, setSite] = useState<Site | null>(null);
  const [error, setError] = useState('');
  const [page, setPage] = useState<Page>('compare');
  const [chosen, setChosen] = useState<[string, string]>(['SUBJ001', 'TVC03']);
  const [order, setOrder] = useState<Order>('id');
  useEffect(() => { loadSite().then(setSite).catch(e => setError(String(e))); }, []);
  const choose = (i: 0 | 1, id: string) => setChosen(c => (i ? [c[0], id] : [id, c[1]]) as [string, string]);

  const nav = (
    <TopNav
      heading={<TopNavHeading heading="Gait explorer" subheading="138 healthy adults · 50 stroke survivors" />}
      centerContent={<>
        {(['compare', 'population', 'procrustes', 'acp', 'guide'] as Page[]).map(p => (
          <TopNavItem key={p} label={p === 'acp' ? 'TP ACP' : p[0].toUpperCase() + p.slice(1)} isSelected={page === p}
            href={`#${p}`} onClick={e => { e.preventDefault(); setPage(p); }} />
        ))}
      </>}
      endContent={<Text type="supporting" size="sm">Data: <Link href={PAPER} target="_blank" rel="noopener">Van Criekinge et al., 2023</Link> · not for clinical use</Text>}
    />
  );
  return (
    <AppShell topNav={nav} variant="surface">
      {error ? <VStack padding={6}><Text>Could not load the data: {error}</Text></VStack>
        : !site ? <VStack padding={6}><Text type="supporting">Loading…</Text></VStack>
        : page === 'compare' ? <Compare site={site} chosen={chosen} choose={choose} order={order} setOrder={setOrder} />
        : page === 'procrustes' ? <ProcrustesLab site={site} />
          : page === 'acp' ? <TpAcp />
        : page === 'population' ? <Population site={site} chosen={chosen} choose={choose} goCompare={() => setPage('compare')} />
        : <Guide counts={site.counts} />}
    </AppShell>
  );
}

function Compare({site, chosen, choose, order, setOrder}: {site: Site; chosen: [string, string]; choose: (i: 0 | 1, id: string) => void;
  order: Order; setOrder: (o: Order) => void}) {
  const [clock, setClock] = useState(player.clock);
  const [playing, setPlaying] = useState(player.playing);
  const [st, setSt] = useState({...player.settings});
  useEffect(() => {
    const l = (t: number, p: boolean) => { setClock(t); setPlaying(p); };
    player.clockListeners.add(l);
    const key = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (e.code === 'Space' && !['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(tag)) { e.preventDefault(); player.toggle(); }
    };
    addEventListener('keydown', key);
    return () => { player.clockListeners.delete(l); removeEventListener('keydown', key); };
  }, []);
  const set = (patch: Partial<typeof st>) => { Object.assign(player.settings, patch); setSt({...player.settings}); player.redraw(); };

  return (
    <VStack height="100%" isScrollable>
      <VStack paddingInline={4} paddingBlockStart={4}>
        <Grid columns={{minWidth: 520, repeat: 'fit'}} gap={4}>
          {[0, 1].map(i => (
            <VStack key={i} height="max(620px, calc(100dvh - 170px))">
              <Panel site={site} subject={chosen[i]} order={order} onSelect={id => choose(i as 0 | 1, id)} />
            </VStack>
          ))}
        </Grid>
      </VStack>
      <VStack padding={4} style={{position: 'sticky', bottom: 0, zIndex: 2}}>
        <Card padding={2} elevation="med">
          <HStack gap={3} vAlign="center" wrap="wrap">
            <Button label={playing ? 'Pause' : 'Play'} variant="primary" onClick={() => player.toggle()} width={84} />
            <StackItem size="fill" style={{minWidth: 140}}>
              <Slider label="Time" isLabelHidden min={0} max={10} step={0.01} value={clock % 10} valueDisplay="none"
                onChange={(v: number) => player.setClock(v)} />
            </StackItem>
            <Text type="supporting" size="sm" hasTabularNumbers>{clock.toFixed(2)} s</Text>
            <SegmentedControl label="How each person is drawn" size="sm" value={st.mode} onChange={v => set({mode: v as Mode})}>
              <SegmentedControlItem value="body" label="Body" />
              <SegmentedControlItem value="skeleton" label="Skeleton" />
              <SegmentedControlItem value="both" label="Both" />
            </SegmentedControl>
            <Popover label="Playback options" placement="above" alignment="end" width={280} content={
              <VStack gap={3}>
                <CheckboxInput label="Align by stride" description="Each person's stride takes the same time on screen"
                  value={st.sync} onChange={v => set({sync: v})} />
                <CheckboxInput label="Follow walker" value={st.follow} onChange={v => set({follow: v})} />
                <CheckboxInput label="Centre-of-mass trail" value={st.trail} onChange={v => set({trail: v})} />
                <Divider />
                <Selector label="Playback speed" size="sm" value={String(st.speed)}
                  options={['0.25', '0.5', '1', '2'].map(v => ({value: v, label: v + '×'}))} onChange={v => set({speed: +v})} />
                <Selector label="List people by" size="sm" value={order}
                  options={[{value: 'id', label: 'Number'}, {value: 'speed', label: 'Walking speed'}, {value: 'flags', label: 'Most findings'}]}
                  onChange={v => setOrder(v as Order)} />
              </VStack>}>
              <Button label="Options" variant="ghost" size="sm" />
            </Popover>
          </HStack>
        </Card>
      </VStack>
    </VStack>
  );
}

function stats(vals: (number | null | undefined)[]) {
  const v = vals.filter((x): x is number => x != null);
  if (!v.length) return null;
  const m = v.reduce((a, b) => a + b, 0) / v.length;
  return {m, sd: Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(1, v.length - 1)), n: v.length};
}

function Population({site, chosen, choose, goCompare}: {site: Site; chosen: [string, string]; choose: (i: 0 | 1, id: string) => void; goCompare: () => void}) {
  const [kx, setKx] = useState('speed'), [ky, setKy] = useState('knee_swing_peak'), [target, setTarget] = useState('1');
  const M = site.meta.metrics, lx = M[kx], ly = M[ky];
  const opts = Object.entries(M).map(([k, d]) => ({value: k, label: `${d.label} (${d.unit})`}));
  const pts = site.index.filter(s => s.m && s.m[kx] != null && s.m[ky] != null);
  const W = 760, H = 520, pl = 58, pb = 46, pt = 14, pr = 14;
  const geo = useMemo(() => {
    const ext = (k: string) => { const v = pts.map(s => s.m[k]); const lo = Math.min(...v), hi = Math.max(...v), p = (hi - lo) * 0.06 || 1; return [lo - p, hi + p]; };
    const [x0, x1] = ext(kx), [y0, y1] = ext(ky);
    return {x0, x1, y0, y1, X: (x: number) => pl + (x - x0) / (x1 - x0) * (W - pl - pr), Y: (y: number) => pt + (y1 - y) / (y1 - y0) * (H - pt - pb)};
  }, [kx, ky, site]);
  const corr = (grp: string) => {
    const p = pts.filter(s => s.group === grp); if (p.length < 5) return '–';
    const a = p.map(s => s.m[kx]), b = p.map(s => s.m[ky]), ma = stats(a).m, mb = stats(b).m;
    let n = 0, da = 0, db = 0; a.forEach((x, i) => { n += (x - ma) * (b[i] - mb); da += (x - ma) ** 2; db += (b[i] - mb) ** 2; });
    return (n / Math.sqrt(da * db)).toFixed(2);
  };
  const row = (k: string, grp: string) => { const s = stats(site.index.filter(x => x.group === grp && x.m).map(x => x.m[k])); return s ? `${fmt(s.m, M[k].nd)} ± ${fmt(s.sd, M[k].nd)} (n=${s.n})` : '–'; };
  const rx = site.ref.metrics[kx];
  const {X, Y, x0, x1, y0, y1} = geo;
  const AX = 'var(--color-text-secondary, #8d96a2)', GR = 'var(--color-border, #23292f)';
  const Stat = ({a, b}: {a: string; b: string}) => <HStack hAlign="between" gap={3}><Text type="supporting" size="sm">{a}</Text><Text size="sm" hasTabularNumbers>{b}</Text></HStack>;
  return (
    <HStack padding={6} gap={6} wrap="wrap" vAlign="start" isScrollable height="100%">
      <StackItem size="fill" style={{minWidth: 320, flexBasis: 640}}>
        <VStack gap={4}>
          <HStack gap={3} wrap="wrap" vAlign="end">
            <Selector label="X axis" size="sm" options={opts} value={kx} onChange={v => v && setKx(v)} />
            <Selector label="Y axis" size="sm" options={opts} value={ky} onChange={v => v && setKy(v)} />
            <Selector label="Click loads into" size="sm" value={target} onChange={v => v && setTarget(v)}
              options={[{value: '0', label: 'Left panel'}, {value: '1', label: 'Right panel'}]} />
          </HStack>
          <Card padding={0}>
            <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Scatter of ${lx.label} against ${ly.label} for every person`}>
              {rx && kx !== 'stance_asym' && <rect x={X(Math.max(rx.p5, x0))} y={pt} height={H - pt - pb}
                width={Math.max(0, X(Math.min(rx.p95, x1)) - X(Math.max(rx.p5, x0)))} fill="var(--color-data-categorical-blue, #74a9ff)" opacity={0.08} />}
              {niceTicks(x0, x1).map(t => <g key={'x' + t}><line x1={X(t)} x2={X(t)} y1={pt} y2={H - pb} stroke={GR} />
                <text x={X(t)} y={H - pb + 16} fill={AX} fontSize={11} textAnchor="middle">{+t.toFixed(2)}</text></g>)}
              {niceTicks(y0, y1).map(t => <g key={'y' + t}><line x1={pl} x2={W - pr} y1={Y(t)} y2={Y(t)} stroke={GR} />
                <text x={pl - 6} y={Y(t) + 4} fill={AX} fontSize={11} textAnchor="end">{+t.toFixed(2)}</text></g>)}
              <text x={(pl + W - pr) / 2} y={H - 10} fill={AX} fontSize={12} textAnchor="middle">{lx.label} ({lx.unit})</text>
              <text transform={`translate(16 ${(pt + H - pb) / 2}) rotate(-90)`} fill={AX} fontSize={12} textAnchor="middle">{ly.label} ({ly.unit})</text>
              {pts.map(s => {
                const on = chosen.includes(s.subject);
                return <circle key={s.subject} cx={X(s.m[kx])} cy={Y(s.m[ky])} r={on ? 7 : 4.5} style={{cursor: 'pointer'}}
                  fill={s.group === 'stroke' ? 'var(--color-data-categorical-red, #f4907e)' : 'var(--color-data-categorical-blue, #74a9ff)'}
                  fillOpacity={on ? 1 : 0.6} stroke={on ? 'var(--color-text-primary)' : 'none'} strokeWidth={1.5}
                  onClick={() => choose(+target as 0 | 1, s.subject)}>
                  <title>{`${s.subject} (${s.group}) · ${lx.label}: ${fmt(s.m[kx], lx.nd)} · ${ly.label}: ${fmt(s.m[ky], ly.nd)}`}</title></circle>;
              })}
            </svg>
          </Card>
          <Text type="supporting" size="sm">Blue: healthy adult · red: stroke survivor · shaded band: middle 90% of healthy adults on the X measure. Click a dot to load that person.</Text>
        </VStack>
      </StackItem>
      <VStack gap={3} width={320}>
        {[kx, ky].map(k => <Card key={k} padding={4}><VStack gap={2}><Heading level={3}>{M[k].label}</Heading>
          <Stat a="Healthy" b={row(k, 'healthy')} /><Stat a="Stroke" b={row(k, 'stroke')} /></VStack></Card>)}
        <Card padding={4}><VStack gap={2}><Heading level={3}>How closely they move together</Heading>
          <Stat a="Healthy (Pearson r)" b={corr('healthy')} /><Stat a="Stroke (Pearson r)" b={corr('stroke')} />
          <Text type="supporting" size="sm">r near ±1 means a strong straight-line link, and near 0 means none. Correlation doesn't show cause, and walking speed affects almost every gait measure.</Text>
        </VStack></Card>
        <Card padding={4}><VStack gap={2}><Heading level={3}>Shown in Compare</Heading>
          <Stat a="Left panel" b={chosen[0]} /><Stat a="Right panel" b={chosen[1]} />
          <Button label="Open Compare" variant="secondary" size="sm" onClick={goCompare} />
        </VStack></Card>
      </VStack>
    </HStack>
  );
}
