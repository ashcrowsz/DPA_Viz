// TP « Analyse de la marche par ACP » : 21 postures alignées de TVC03/BWA6, ACP, reconstruction live et réponses.
import {useEffect, useMemo, useState, type ReactNode} from 'react';
import {VStack} from '@astryxdesign/core/VStack';
import {HStack} from '@astryxdesign/core/HStack';
import {Grid} from '@astryxdesign/core/Grid';
import {Card} from '@astryxdesign/core/Card';
import {Heading} from '@astryxdesign/core/Heading';
import {Text} from '@astryxdesign/core/Text';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Slider} from '@astryxdesign/core/Slider';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {SIDE} from './data';

type V3 = [number, number, number];
type TP = {markers: string[]; segs: [number, number][]; t: number[]; P: V3[][]; B: V3[][]; A: V3[][];
  mu: number[]; lam: number[]; V: number[][]; scores: number[][]; results: any};

const AX = 'var(--color-text-secondary, #8d96a2)', GRID = 'var(--color-border, #23292f)';
const C1 = '#6aa9ff', C2 = '#ffb25b', GREEN = '#4cc38a';
const f = (x: number, d = 1) => x.toLocaleString('fr-FR', {maximumFractionDigits: d, minimumFractionDigits: d});

function recon(tp: TP, i: number, k: number, extra?: {pc: number; c: number}): V3[] {
  const out = tp.mu.slice();
  for (let j = 0; j < k; j++) for (let l = 0; l < 30; l++) out[l] += tp.scores[i][j] * tp.V[l][j];
  if (extra) for (let l = 0; l < 30; l++) out[l] = tp.mu[l] + extra.c * Math.sqrt(tp.lam[extra.pc]) * tp.V[l][extra.pc];
  return Array.from({length: 10}, (_, m) => [out[3 * m], out[3 * m + 1], out[3 * m + 2]] as V3);
}
const err = (a: V3[], b: V3[]) => a.reduce((s, p, m) => s + Math.hypot(p[0] - b[m][0], p[1] - b[m][1], p[2] - b[m][2]), 0) / a.length;

function Side({poses, segs, title}: {poses: {X: V3[]; color: string; dash?: boolean}[]; segs: [number, number][]; title: string}) {
  const W = 260, H = 440, s = 0.3, cx = W / 2, cz = 220;
  const P = (p: V3) => [cx + p[0] * s, cz - p[2] * s];
  return <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label={title}>
    <text x={8} y={16} fill={AX} fontSize={11}>{title}</text>
    <line x1={10} x2={W - 10} y1={cz + 730 * s} y2={cz + 730 * s} stroke={GRID} />
    {poses.map((q, n) => <g key={n}>
      {segs.map(([a, b], j) => { const [x1, y1] = P(q.X[a]), [x2, y2] = P(q.X[b]);
        return <line key={j} x1={x1} y1={y1} x2={x2} y2={y2} stroke={q.color} strokeWidth={2} strokeDasharray={q.dash ? '4 3' : undefined} />; })}
      {q.X.map((p, m) => { const [x, y] = P(p); const c = m === 8 ? GREEN : m === 9 ? '#ff8a3d' : q.color;
        return <circle key={m} cx={x} cy={y} r={m >= 8 ? 4.5 : 2.5} fill={c} />; })}
    </g>)}
  </svg>;
}

function Lines({series, x, xl, yl, cursor, h = 170, bars}: {series: {y: number[]; color: string; label: string}[]; x: number[]; xl: string; yl: string; cursor?: number; h?: number; bars?: boolean}) {
  const W = 420, pl = 44, pb = 26, pt = 8, pr = 8;
  const all = series.flatMap(s => s.y); let lo = Math.min(0, ...all), hi = Math.max(...all); const pad = (hi - lo) * 0.06 || 1; hi += pad; if (lo < 0) lo -= pad;
  const X = (v: number) => pl + (v - x[0]) / (x[x.length - 1] - x[0] || 1) * (W - pl - pr), Y = (v: number) => pt + (hi - v) / (hi - lo) * (h - pt - pb);
  const ticks = [lo, (lo + hi) / 2, hi];
  return <svg viewBox={`0 0 ${W} ${h}`} width="100%" height={h} role="img" aria-label={yl}>
    {ticks.map((t, i) => <g key={i}><line x1={pl} x2={W - pr} y1={Y(t)} y2={Y(t)} stroke={GRID} /><text x={pl - 4} y={Y(t) + 3} fill={AX} fontSize={9} textAnchor="end">{f(t, Math.abs(hi - lo) < 10 ? 1 : 0)}</text></g>)}
    {lo < 0 && <line x1={pl} x2={W - pr} y1={Y(0)} y2={Y(0)} stroke={AX} strokeWidth={0.5} />}
    <text x={pl} y={h - 4} fill={AX} fontSize={9}>{f(x[0], 2)}</text><text x={W - pr} y={h - 4} fill={AX} fontSize={9} textAnchor="end">{f(x[x.length - 1], bars ? 0 : 2)}</text>
    <text x={(W + pl) / 2} y={h - 4} fill={AX} fontSize={9} textAnchor="middle">{xl}</text>
    {series.map((s, n) => bars
      ? s.y.map((v, i) => <rect key={`${n}-${i}`} x={X(x[i]) - 5} width={10} y={Y(v)} height={Y(lo) - Y(v)} fill={s.color} />)
      : <path key={n} d={s.y.map((v, i) => `${i ? 'L' : 'M'}${X(x[i]).toFixed(1)},${Y(v).toFixed(1)}`).join('')} fill="none" stroke={s.color} strokeWidth={2} />)}
    {cursor !== undefined && <line x1={X(cursor)} x2={X(cursor)} y1={pt} y2={h - pb} stroke="#fff" strokeOpacity={0.6} />}
    {series.length > 1 && series.map((s, n) => <text key={n} x={W - pr - 4} y={pt + 12 + n * 12} fill={s.color} fontSize={10} textAnchor="end">{s.label}</text>)}
  </svg>;
}

const Q = ({n, title, children}: {n: string; title: string; children: ReactNode}) =>
  <Card padding={4}><VStack gap={1.5}><HStack gap={1.5} vAlign="center"><Badge label={n} /><Heading level={4}>{title}</Heading></HStack>
    <Text size="sm" textWrap="pretty">{children}</Text></VStack></Card>;

export function TpAcp() {
  const [tp, setTp] = useState<TP | null>(null);
  const [i, setI] = useState(10), [k, setK] = useState('2'), [c, setC] = useState(1), [pc, setPc] = useState('0'), [play, setPlay] = useState(false);
  useEffect(() => { fetch('data/tp_acp.json').then(r => r.json()).then(setTp); }, []);
  useEffect(() => { if (!play) return; const h = setInterval(() => setI(v => (v + 1) % 21), 180); return () => clearInterval(h); }, [play]);
  const errs = useMemo(() => tp ? [1, 2, 3].map(kk => tp.A.map((a, ii) => err(a, recon(tp, ii, kk)))) : null, [tp]);
  if (!tp || !errs) return <Text>Chargement…</Text>;
  const R = tp.results, kk = Number(k), rec = recon(tp, i, kk), mode = recon(tp, 0, 0, {pc: Number(pc), c});
  const cum = R.Q8.cumul_pct as number[], part = R.Q8.part_pct as number[];
  const disp = R.Q6.dispersion_mm2 as Record<string, number>;
  const order = Object.entries(disp).sort((a, b) => b[1] - a[1]);
  return <VStack gap={4}>
    <VStack gap={1.5}>
      <Heading level={1} type="display-3">TP : la marche par ACP</Heading>
      <Text color="secondary" type="large" textWrap="pretty">
        21 postures (t = 1,00 à 2,00 s, pas de 0,05 s) de 10 marqueurs, fichier BWA6.c3d de TVC03. Chaque posture est centrée sur son barycentre,
        alignée sur la première par Procrustes (rotation propre, sans échelle), mise en ligne de 30 coordonnées, puis l'ACP est calculée sur
        S = CᵀC/(n−1). Rejouez la seconde de marche, choisissez le nombre d'axes et voyez l'erreur de reconstruction en direct.
      </Text>
    </VStack>

    <Grid columns={{minWidth: 340}} gap={3}>
      <Card padding={4}><VStack gap={3}>
        <Heading level={3}>Reconstruction</Heading>
        <HStack gap={2} vAlign="center"><Button label={play ? 'Pause' : 'Lecture'} variant="secondary" size="sm" onClick={() => setPlay(p => !p)} />
          <Slider label={`Instant : ${f(tp.t[i], 2)} s`} min={0} max={20} step={1} value={i} onChange={(v: number) => setI(v)} /></HStack>
        <SegmentedControl label="Axes gardés k" size="sm" layout="fill" value={k} onChange={v => setK(String(v))}>
          {['1', '2', '3', '30'].map(x => <SegmentedControlItem key={x} value={x} label={x === '30' ? 'tous' : `${x} axe${x === '1' ? '' : 's'}`} />)}
        </SegmentedControl>
        <Side title="Vue de côté (x, z) — A aligné (gris) et reconstruction (bleu)" segs={tp.segs}
          poses={[{X: tp.A[i], color: '#9aa3ad'}, {X: rec, color: C1, dash: true}]} />
        <HStack gap={3}><VStack gap={0}><Text type="supporting" size="sm">Erreur e⁽ᵏ⁾</Text><Text size="lg" weight="bold">{f(err(tp.A[i], rec), 2)} mm</Text></VStack>
          <VStack gap={0}><Text type="supporting" size="sm">Variance gardée</Text><Text size="lg" weight="bold">{f(kk >= 30 ? 100 : cum[kk - 1], 1)} %</Text></VStack></HStack>
      </VStack></Card>

      <Card padding={4}><VStack gap={2}>
        <Heading level={3}>Scores et chevilles</Heading>
        <Text type="supporting" size="sm">x des chevilles alignées (gauche vert, droite orange)</Text>
        <Lines x={tp.t} xl="t (s)" yl="x chevilles" cursor={tp.t[i]} series={[{y: tp.A.map(a => a[8][0]), color: GREEN, label: 'LANK x'}, {y: tp.A.map(a => a[9][0]), color: '#ff8a3d', label: 'RANK x'}]} />
        <Text type="supporting" size="sm">Scores PC1 et PC2 (mm)</Text>
        <Lines x={tp.t} xl="t (s)" yl="scores" cursor={tp.t[i]} series={[{y: tp.scores.map(s => s[0]), color: C1, label: 'PC1'}, {y: tp.scores.map(s => s[1]), color: C2, label: 'PC2'}]} />
        <Text type="supporting" size="sm">Erreur de reconstruction (mm) avec 1, 2, 3 axes</Text>
        <Lines x={tp.t} xl="t (s)" yl="erreur" cursor={tp.t[i]} series={[{y: errs[0], color: C1, label: '1 axe'}, {y: errs[1], color: C2, label: '2 axes'}, {y: errs[2], color: GREEN, label: '3 axes'}]} />
      </VStack></Card>

      <Card padding={4}><VStack gap={3}>
        <Heading level={3}>Que décrit un axe ?</Heading>
        <SegmentedControl label="Axe" size="sm" layout="fill" value={pc} onChange={v => setPc(String(v))}>
          {['0', '1', '2'].map(x => <SegmentedControlItem key={x} value={x} label={`PC${Number(x) + 1}`} />)}
        </SegmentedControl>
        <Slider label={`µ + c·√λ·v, c = ${f(c, 1)}`} min={-2} max={2} step={0.1} value={c} onChange={(v: number) => setC(v)} />
        <Side title={`PC${Number(pc) + 1} (${f(part[Number(pc)], 1)} %), √λ = ${f(Math.sqrt(tp.lam[Number(pc)]), 0)} mm`} segs={tp.segs}
          poses={[{X: recon(tp, 0, 0), color: '#5b636c'}, {X: mode, color: SIDE.L ?? C1}]} />
        <Text type="supporting" size="sm">Gris : posture moyenne µ. PC1 croise les chevilles (poids x : gauche {f(R.Q9.poids.LANK_x, 3)}, droite {f(R.Q9.poids.RANK_x, 3)}).</Text>
      </VStack></Card>
    </Grid>

    <Grid columns={{minWidth: 420}} gap={3}>
      <Card padding={4}><VStack gap={2}><Heading level={3}>Variance expliquée</Heading>
        <Lines bars x={part.slice(0, 10).map((_, j) => j + 1)} xl="axe" yl="% variance" series={[{y: part.slice(0, 10), color: C1, label: '%'}]} />
        <Text size="sm">Cumul : {cum.slice(0, 4).map(v => f(v, 1) + ' %').join(' → ')}. <b>{R.Q8.axes_95} axes</b> pour 95 %, <b>{R.Q8.axes_99}</b> pour 99 %.</Text>
      </VStack></Card>
      <Card padding={4}><VStack gap={2}><Heading level={3}>Dispersion 3D par marqueur dₘ (mm²)</Heading>
        <VStack gap={0.5}>{order.map(([m, v]) => <HStack key={m} gap={2} vAlign="center">
          <Text size="sm" style={{width: 48}}>{m}</Text>
          <svg width="100%" height={12} viewBox="0 0 300 12" preserveAspectRatio="none"><rect width={300 * v / order[0][1]} height={12} fill={m === 'LANK' ? GREEN : m === 'RANK' ? '#ff8a3d' : '#5b636c'} /></svg>
          <Text size="sm" style={{width: 52, textAlign: 'right'}}>{f(v, 0)}</Text></HStack>)}</VStack>
        <Text size="sm">Les deux chevilles font {f(R.Q6.part_deux_premiers_pct, 1)} % de la dispersion. Corrélation des x : <b>r = {f(R.Q6.r, 3)}</b>.</Text>
      </VStack></Card>
    </Grid>

    <Heading level={2}>Réponses</Heading>
    <Grid columns={{minWidth: 420}} gap={3}>
      <Q n="Q1" title="Taille des données">30 valeurs par posture, 630 pour la séquence. À 1,50 s : image {R.Q1.image_fichier_1_50s} du fichier, indice {R.Q1.indice_selection_1_50s} de la sélection.</Q>
      <Q n="Q2" title="Pourquoi aligner">Après alignement, 1,00 s et 1,20 s restent à {f(R.Q2.moyenne_distance_1_00_1_20_mm)} mm en moyenne : l'alignement enlève position et orientation, pas le changement de posture. La progression se mesure sur les centres bruts (barycentre : {f(R.Q2.progression_barycentre_mm, 0)} mm, bassin : {f(R.Q2.progression_bassin_mm, 0)} mm en 1 s). Contrôles : barycentres de A ≈ 1e−13 mm, distances conservées ≈ 1e−12 mm.</Q>
      <Q n="Q3" title="Retrouver un point dans M">Genou droit = colonnes 21–23 ; M[10, 21] = A[10, 7, 0] = {f(R.Q3.M_10_21, 2)} mm.</Q>
      <Q n="Q4" title="Posture moyenne">Genou droit à 1,50 s : aligné ({R.Q4.aligne.map((v: number) => f(v)).join(' ; ')}), moyen ({R.Q4.moyenne.map((v: number) => f(v)).join(' ; ')}), écart ({R.Q4.difference.map((v: number) => f(v)).join(' ; ')}) mm. z &lt; 0 : l'origine est le barycentre du corps, le genou est dessous. Centrage 1 = par posture (sur les marqueurs) ; centrage 2 = par coordonnée (sur le temps).</Q>
      <Q n="Q5" title="Covariance à la main">S = [[4, 2], [2, 1]] : la coordonnée 1 varie le plus. Avec (1, 0, −1) en seconde colonne : variance 1, covariance −2.</Q>
      <Q n="Q6" title="Marqueurs liés">Les plus dispersés : RANK et LANK. var G = {f(R.Q6.var_LANK_x, 0)}, var D = {f(R.Q6.var_RANK_x, 0)}, cov = {f(R.Q6.cov, 0)} mm², r = {f(R.Q6.r, 3)} : quand une cheville avance, l'autre recule, dans le repère du corps aligné.</Q>
      <Q n="Q7" title="Valeurs propres à la main">λ = 5 et 0 ; scores sur l'axe 1 : A = −√5, B = 0, D = +√5, variance 5. Sur l'axe 2 tous nuls : les trois points sont alignés.</Q>
      <Q n="Q8" title="Combien d'axes">PC1 {f(part[0])} %, PC2 {f(part[1])} %, PC3 {f(part[2])} %. 2 axes pour 95 %, 3 pour 99 %. C a 21 lignes centrées : rang ≤ 20, donc au moins 10 valeurs propres nulles sur 30. tr S = Σλ = {f(R.controle_trace[0], 0)} mm².</Q>
      <Q n="Q9" title="Interpréter PC1">Score PC1 minimal à {f(R.Q9.instant_min_PC1_s, 2)} s ({f(R.Q9.score_min, 0)} mm). +100 mm de PC1 : cheville gauche {f(R.Q9.effet_100mm.LANK_x)} mm, droite +{f(R.Q9.effet_100mm.RANK_x)} mm en x. PC1 est l'alternance des jambes.</Q>
      <Q n="Q10" title="Erreur avec deux scores">1,50 s : {f(R.Q10.table['1.50'].PC1, 2)} → {f(R.Q10.table['1.50'].PC1_PC2, 2)} mm (gain {f(R.Q10.table['1.50'].gain, 2)}). 1,75 s : {f(R.Q10.table['1.75'].PC1, 2)} → {f(R.Q10.table['1.75'].PC1_PC2, 2)} mm (gain {f(R.Q10.table['1.75'].gain, 2)}). Gain maximal à {f(R.Q10.instant_gain_max_s, 2)} s ({f(R.Q10.gain_max_mm)} mm). 98 % de variance est une moyenne, dominée par les chevilles : certains instants gardent ~1 cm d'erreur.</Q>
      <Q n="Q11" title="Effet de l'alignement">Variance totale P {f(R.Q11.P.variance_totale_mm2, 0)}, B {f(R.Q11.B.variance_totale_mm2, 0)}, A {f(R.Q11.A.variance_totale_mm2, 0)} mm² ; part de PC1 {f(R.Q11.P.part_PC1_pct)} %, {f(R.Q11.B.part_PC1_pct)} %, {f(R.Q11.A.part_PC1_pct)} %. La part est un rapport : on retire translation et rotation, le mouvement des jambes domine davantage ce qui reste.</Q>
      <Q n="Bilan" title="Les quatre questions">1. Les chevilles bougent le plus (54 %). 2. Elles sont en opposition (r ≈ −0,99). 3. Deux nombres gardent 98,3 % de la variance, trois 99,7 %. 4. Avec deux nombres, l'erreur va de 2 à 12 mm selon l'instant. Limite : une seule seconde de marche d'un seul sujet.</Q>
    </Grid>
  </VStack>;
}
