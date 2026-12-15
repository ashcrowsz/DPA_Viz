// One comparison panel: person picker, 3D stage, and Reading / Metrics / Curves.
import {useEffect, useMemo, useRef, useState} from 'react';
import {Card} from '@astryxdesign/core/Card';
import {VStack} from '@astryxdesign/core/VStack';
import {HStack} from '@astryxdesign/core/HStack';
import {StackItem} from '@astryxdesign/core/Stack';
import {Grid} from '@astryxdesign/core/Grid';
import {Selector} from '@astryxdesign/core/Selector';
import {Button} from '@astryxdesign/core/Button';
import {Badge} from '@astryxdesign/core/Badge';
import {Text} from '@astryxdesign/core/Text';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {Table} from '@astryxdesign/core/Table';
import {fmt, loadSubject, loadTrial, SIDE, tokenColor, type Site, type Subject, type SubjectDetail} from './data';
import {camera, Viewer} from './engine';
import {player} from './player';
import {CurveChart, ZBar, type Cursors} from './Charts';

export type Order = 'id' | 'speed' | 'flags';

export function Panel({site, subject, onSelect, order}: {site: Site; subject: string; onSelect: (id: string) => void; order: Order}) {
  const s = site.index.find(x => x.subject === subject) as Subject;
  const [trial, setTrial] = useState(s.trials[0].key);
  const [tab, setTab] = useState('read');
  const [detail, setDetail] = useState<SubjectDetail | null>(null);
  const [status, setStatus] = useState('loading…');
  const canvas = useRef<HTMLCanvasElement>(null);
  const viewer = useRef<Viewer | null>(null);
  const eventsRef = useRef<HTMLSpanElement>(null);
  const cursors = useMemo<Cursors>(() => new Set(), []);

  useEffect(() => { setTrial(s.trials[0].key); setDetail(null); loadSubject(subject).then(setDetail).catch(() => setDetail(null)); }, [subject]);

  // 3D viewer: created once, registered with the shared animation loop.
  useEffect(() => {
    const v = new Viewer(canvas.current);
    v.colors = {L: tokenColor('--color-data-categorical-blue', '#74a9ff'), R: tokenColor('--color-data-categorical-red', '#f4907e'),
      grid: tokenColor('--color-border', '#1d232a'), com: '#e6b450'};
    viewer.current = v;
    const frame = (clock: number, st: typeof player.settings) => {
      const {f, events} = v.draw(clock, st);
      if (eventsRef.current) eventsRef.current.textContent = events.join(' · ');
      const ph = {L: v.phaseOf(f, 'L'), R: v.phaseOf(f, 'R')};
      cursors.forEach(c => c(ph));
    };
    player.views.add(frame);
    let drag: number[] | null = null;
    const cv = canvas.current;
    const down = (e: PointerEvent) => { drag = [e.clientX, e.clientY, camera.yaw, camera.pitch]; cv.setPointerCapture(e.pointerId); };
    const up = () => { drag = null; };
    const move = (e: PointerEvent) => {
      if (!drag) return;
      camera.yaw = drag[2] + (e.clientX - drag[0]) * 0.01;
      camera.pitch = Math.max(-1.4, Math.min(1.4, drag[3] + (e.clientY - drag[1]) * 0.01));
      player.redraw();
    };
    const wheel = (e: WheelEvent) => { e.preventDefault(); v.zoom *= Math.exp(-e.deltaY * 0.001); player.redraw(); };
    cv.addEventListener('pointerdown', down); cv.addEventListener('pointerup', up); cv.addEventListener('pointermove', move);
    cv.addEventListener('wheel', wheel, {passive: false});
    const ro = new ResizeObserver(() => player.redraw()); ro.observe(cv);
    return () => { player.views.delete(frame); ro.disconnect(); cv.removeEventListener('pointerdown', down);
      cv.removeEventListener('pointerup', up); cv.removeEventListener('pointermove', move); cv.removeEventListener('wheel', wheel); };
  }, []);

  useEffect(() => {
    let live = true;
    setStatus('loading…'); viewer.current.D = null; player.redraw();
    loadTrial(trial).then(D => { if (!live) return; viewer.current.D = D; setStatus(''); player.redraw(); })
      .catch(() => live && setStatus('could not load this trial'));
    return () => { live = false; };
  }, [trial]);

  const list = useMemo(() => {
    let l = site.index.filter(x => x.group === s.group);
    if (order === 'speed') l = [...l].sort((a, b) => (a.m?.speed ?? 9) - (b.m?.speed ?? 9));
    if (order === 'flags') l = [...l].sort((a, b) => (b.flags ?? 0) - (a.flags ?? 0));
    return l;
  }, [site, s.group, order]);
  const step = (d: number) => { const i = list.findIndex(x => x.subject === subject); onSelect(list[(i + d + list.length) % list.length].subject); };

  return (
    <Card padding={0} height="100%">
      <VStack height="100%">
        <HStack gap={2} padding={3} paddingBlockEnd={2} wrap="wrap" vAlign="center">
          <Selector label="Group" isLabelHidden size="sm" variant="secondary" value={s.group}
            options={[{value: 'healthy', label: 'Healthy adults'}, {value: 'stroke', label: 'Stroke survivors'}]}
            onChange={g => onSelect(site.index.find(x => x.group === g).subject)} />
          <Selector label="Person" isLabelHidden size="sm" hasSearch searchPlaceholder="Find a person…" value={subject}
            options={list.map(x => ({value: x.subject, label: x.subject + (x.m?.speed ? ` · ${x.m.speed.toFixed(2)} m/s` : '')}))}
            onChange={v => v && onSelect(v)} />
          <Selector label="Walking trial" isLabelHidden size="sm" variant="ghost" value={trial}
            options={s.trials.map(t => ({value: t.key, label: t.name.replace('.c3d', '')}))} onChange={v => v && setTrial(v)} />
          <StackItem size="fill"><Text type="supporting"> </Text></StackItem>
          <Button label="Previous person" variant="ghost" size="sm" onClick={() => step(-1)}>‹</Button>
          <Button label="Next person" variant="ghost" size="sm" onClick={() => step(1)}>›</Button>
        </HStack>
        <HStack gap={3} paddingInline={4} paddingBlockEnd={3} wrap="wrap" vAlign="center">
          <Badge variant={s.group === 'stroke' ? 'red' : 'blue'} label={s.group === 'stroke' ? 'Stroke survivor' : 'Healthy adult'} />
          {s.height_m && <Text type="supporting">height <Text weight="semibold" color="primary">{s.height_m} m</Text></Text>}
          {s.mass_kg && <Text type="supporting">mass <Text weight="semibold" color="primary">{s.mass_kg} kg</Text></Text>}
          {s.m?.speed != null && <Text type="supporting">speed <Text weight="semibold" color="primary">{s.m.speed.toFixed(2)} m/s</Text></Text>}
          {s.m?.cadence != null && <Text type="supporting">cadence <Text weight="semibold" color="primary">{Math.round(s.m.cadence)}</Text> steps/min</Text>}
          {s.emg === false && <Badge label="No usable EMG" />}
          {s.assisted && <Badge variant="warning" label="Held therapist's hand" />}
        </HStack>
        <StackItem style={{flex: '1 1 52%', minHeight: 220, position: 'relative', borderBlock: '1px solid var(--color-border)',
          background: 'radial-gradient(120% 90% at 50% 35%, var(--color-background-surface), var(--color-background-body))'}}>
          <canvas ref={canvas} aria-label={`${subject} walking, 3D view. Drag to rotate, scroll to zoom.`}
            style={{position: 'absolute', inset: 0, width: '100%', height: '100%', cursor: 'grab', touchAction: 'none'}} />
          <HStack paddingInline={4} paddingBlock={3} gap={2} style={{position: 'absolute', insetInline: 0, bottom: 0, pointerEvents: 'none'}}>
            <Text type="supporting" size="sm"><span ref={eventsRef} /></Text>
            <StackItem size="fill"><Text type="supporting" size="sm" justify="end">{status}</Text></StackItem>
          </HStack>
        </StackItem>
        <HStack paddingInline={3} paddingBlockStart={3}>
          <SegmentedControl label="Panel view" size="sm" value={tab} onChange={setTab}>
            <SegmentedControlItem value="read" label="Reading" />
            <SegmentedControlItem value="metrics" label="Metrics" />
            <SegmentedControlItem value="curves" label="Curves" />
          </SegmentedControl>
        </HStack>
        <StackItem isScrollable style={{flex: '1 1 48%', minHeight: 0}}>
          <VStack padding={4} paddingBlockStart={3} gap={3}>
            {!detail ? <Text type="supporting">Loading…</Text>
              : tab === 'read' ? <Reading detail={detail} site={site} />
              : tab === 'metrics' ? <MetricsTable detail={detail} site={site} />
              : <Curves detail={detail} site={site} cursors={cursors} />}
          </VStack>
        </StackItem>
      </VStack>
    </Card>
  );
}

const DOT = {ok: 'success', note: 'warning', flag: 'error'} as const;

function Reading({detail, site}: {detail: SubjectDetail; site: Site}) {
  return (
    <VStack gap={3}>
      <HStack gap={4} wrap="wrap">
        {(['ok', 'note', 'flag'] as const).map(k => <HStack key={k} gap={1.5} vAlign="center">
          <StatusDot variant={DOT[k]} label={k} /><Text type="supporting" size="sm">{{ok: 'typical', note: 'worth noting', flag: 'clearly different from healthy adults'}[k]}</Text></HStack>)}
      </HStack>
      {detail.findings.map((f, i) => (
        <HStack key={i} gap={3} vAlign="start">
          <StackItem style={{paddingTop: 'var(--spacing-1-5, 6px)'}}><StatusDot variant={DOT[f.level]} label={f.level} /></StackItem>
          <Text>{f.text}</Text>
        </HStack>
      ))}
      <Text type="supporting" size="sm">
        Automatic description of one lab recording, compared with the {site.counts.healthy} healthy adults in this dataset (aged 21–86). It isn't a clinical
        assessment. Which side a stroke affected isn't in the shared data, so the "more affected side" is inferred from stance time.
        Based on {detail.metrics.n_strides} strides, {detail.metrics.n_clean} with a clean force-plate strike.
      </Text>
    </VStack>
  );
}

function MetricsTable({detail, site}: {detail: SubjectDetail; site: Site}) {
  const m = detail.metrics;
  const rows = Object.entries(site.meta.metrics).filter(([k]) => k !== 'stance_asym').map(([k, d]) => {
    const R = site.ref.metrics[k];
    const vals = (d.sided ? [['L', m[k + '_L']], ['R', m[k + '_R']]] : [['', m[k]]]).filter(([, x]) => x !== null && x !== undefined) as [string, number][];
    return {id: k, d, R, vals};
  });
  return (
    <VStack gap={3}>
      <Table data={rows} idKey="id" density="compact" columns={[
        {key: 'measure', header: 'Measure', renderCell: r => <VStack><Text>{r.d.label}</Text><Text type="supporting" size="sm">{r.d.unit}</Text></VStack>},
        {key: 'value', header: 'This person', align: 'end', renderCell: r => r.vals.length
          ? <HStack gap={2} hAlign="end">{r.vals.map(([sd, x]) => <Text key={sd} hasTabularNumbers>
              {sd && <Text color="secondary" size="sm">{sd} </Text>}{fmt(x, r.d.nd)}</Text>)}</HStack>
          : <Text color="secondary">–</Text>},
        {key: 'ref', header: 'Healthy', align: 'end', renderCell: r => <Text color="secondary" hasTabularNumbers>{fmt(r.R.mean, r.d.nd)} ± {fmt(r.R.sd, r.d.nd)}</Text>},
        {key: 'z', header: 'vs healthy', renderCell: r => <ZBar marks={r.vals.map(([sd, x]) => {
          const z = (x - r.R.mean) / (r.R.sd || 1);
          return {z, color: sd === 'L' ? SIDE.L : sd === 'R' ? SIDE.R : 'var(--color-text-primary)', title: `${sd || 'value'} ${fmt(x, r.d.nd)}, ${fmt(z, 1)} SD from the healthy mean`};
        })} />},
      ]} />
      <Text type="supporting" size="sm">
        L is the left leg and R the right. The bar spans 3 SD either side of the healthy mean, and its tinted ends are more than 2 SD away.
        Push-off power and ground force need a clean force-plate strike, and are blank without one. The healthy reference covers ages 21–86 together.
      </Text>
    </VStack>
  );
}

function Curves({detail, site, cursors}: {detail: SubjectDetail; site: Site; cursors: Cursors}) {
  return (
    <VStack gap={3}>
      <HStack gap={4} wrap="wrap">
        <Text type="supporting" size="sm"><span style={{color: SIDE.L}}>━ left leg</span></Text>
        <Text type="supporting" size="sm"><span style={{color: SIDE.R}}>━ right leg</span></Text>
        <Text type="supporting" size="sm">Shaded: healthy mean ± 1 SD</Text>
        <Text type="supporting" size="sm">Dashed line: the moment shown in 3D</Text>
        <Text type="supporting" size="sm">X axis: % of the stride, from one foot strike to the next</Text>
      </HStack>
      <Grid columns={{minWidth: 220, repeat: 'fill'}} gap={3}>
        {site.meta.curves.map(c => (
          <Card key={c.key} padding={2} variant="muted">
            <VStack gap={1}>
              <Text size="sm" weight="semibold">{c.label} <Text type="supporting" size="sm">{c.unit}</Text></Text>
              <CurveChart def={c} detail={detail} refCurves={site.ref.curves} cursors={cursors} />
            </VStack>
          </Card>
        ))}
      </Grid>
    </VStack>
  );
}
