"""Subject explorer: pick any subject and trial and watch them walk in 3D, two side by side.

Usage:  python -m gaitkit.explorer [DATA_ROOT] [OUT_DIR] [--step 2]
Writes OUT_DIR/index.html plus OUT_DIR/data/*.js (one small file per walking trial,
loaded on demand so the page works straight from disk, no server needed).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .inventory import is_static, subject_id
from .viz3d import trial_payload

GROUP_DIRS = {"healthy": "138_HealthyPiG_10.05", "stroke": "50_StrokePiG"}


def _compact(payload: dict) -> dict:
    """Integer millimetres keep the files small without visible loss."""
    def r(v):
        return None if v is None else int(round(v))
    payload["frames"] = [[[r(v) for v in m] for m in fr] for fr in payload["frames"]]
    if "com" in payload:
        payload["com"] = [[r(v) for v in p] for p in payload["com"]]
    payload.pop("title", None)
    return payload


def subject_info(root: Path) -> dict:
    info = {}
    anth = root / "inventory" / "subjects_anthropometrics.csv"
    if anth.exists():
        for r in pd.read_csv(anth).itertuples():
            info[r.subject] = {"mass_kg": None if pd.isna(r.Bodymass) else round(r.Bodymass, 1),
                               "height_m": None if pd.isna(r.Height) else round(r.Height / 1000, 2)}
    strides = root / "processed" / "strides.csv"
    if strides.exists():
        s = pd.read_csv(strides)
        for subj, g in s.groupby("subject"):
            d = info.setdefault(subj, {})
            d["speed_m_s"] = None if g.speed_m_s.isna().all() else round(float(g.speed_m_s.median()), 2)
            d["cadence"] = round(float(g.cadence_steps_min.median()))
            st = g.groupby("side").stance_pct.median()
            d["stance_L"] = None if "L" not in st else round(float(st["L"]))
            d["stance_R"] = None if "R" not in st else round(float(st["R"]))
            d["assisted"] = bool(g.assisted.any())
    subj = root / "inventory" / "subjects.csv"
    if subj.exists():
        for r in pd.read_csv(subj).itertuples():
            info.setdefault(r.subject, {})["emg"] = bool(r.has_emg)
    return info


def build(root: Path, out: Path, step: int = 2, page_only: bool = False) -> Path:
    (out / "data").mkdir(parents=True, exist_ok=True)
    info = subject_info(root)
    index = []
    for group, d in GROUP_DIRS.items():
        for sdir in sorted(p for p in (root / d).iterdir() if p.is_dir()):
            subj = subject_id(group, sdir.name)
            trials = []
            for f in sorted(sdir.glob("*.c3d")):
                if is_static(group, f.name):
                    continue
                key = f"{subj}_{f.stem}".replace(" ", "").replace("(", "_").replace(")", "")
                if page_only:
                    if (out / "data" / f"{key}.js").exists():
                        trials.append({"key": key, "name": f.name})
                    continue
                try:
                    p = _compact(trial_payload(f, step=step))
                except Exception as e:  # noqa: BLE001
                    print("skip", f, e)
                    continue
                if not p["frames"]:
                    continue
                js = f"window.TRIALS=window.TRIALS||{{}};window.TRIALS[{json.dumps(key)}]={json.dumps(p, separators=(',', ':'))};"
                (out / "data" / f"{key}.js").write_text(js, encoding="utf-8")
                trials.append({"key": key, "name": f.name})
            if trials:
                index.append({"subject": subj, "group": group, "trials": trials, **info.get(subj, {})})
        print(f"{group}: done")
    index.sort(key=lambda s: (s["group"], int("".join(ch for ch in s["subject"] if ch.isdigit()))))
    html = PAGE.replace("__INDEX__", json.dumps(index, separators=(",", ":")))
    (out / "index.html").write_text(html, encoding="utf-8")
    return out / "index.html"


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Gait explorer</title>
<style>
:root{--bg:#0f1317;--panel:#161c22;--line:#26303a;--text:#dde3ea;--muted:#8a96a3;--l:#5aa9ff;--r:#ff7a6b;--com:#e5c07b}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--text);font:13px/1.4 system-ui,sans-serif}
header{display:flex;align-items:center;gap:16px;padding:10px 16px;border-bottom:1px solid var(--line)}
header h1{font-size:15px;margin:0;font-weight:600}header .hint{color:var(--muted)}
#views{display:grid;grid-template-columns:1fr 1fr;gap:1px;background:var(--line);height:calc(100% - 96px)}
.view{position:relative;background:var(--bg);display:flex;flex-direction:column;min-width:0}
.ctl{display:flex;flex-wrap:wrap;gap:6px;padding:8px 10px;background:var(--panel);border-bottom:1px solid var(--line)}
select,button{background:#222b35;color:var(--text);border:1px solid #3a4652;border-radius:4px;padding:4px 8px;font:inherit}
button{cursor:pointer}button:hover{border-color:#5a6875}
.facts{display:flex;flex-wrap:wrap;gap:4px 14px;padding:6px 10px;color:var(--muted);font-size:12px;min-height:28px}
.facts b{color:var(--text);font-weight:600}.tag{padding:0 6px;border-radius:3px;background:#2b3540;color:var(--text)}
.tag.stroke{background:#5a2a2a}.tag.healthy{background:#1f3d5a}.tag.warn{background:#5a4a1f}
canvas{flex:1;width:100%;min-height:0;cursor:grab;touch-action:none}
.ev{position:absolute;left:12px;bottom:10px;font-size:12px}.l{color:var(--l)}.r{color:var(--r)}
footer{display:flex;align-items:center;gap:10px;padding:8px 16px;border-top:1px solid var(--line);height:48px}
footer input[type=range]{flex:1}#clock{font-variant-numeric:tabular-nums;width:110px;color:var(--muted)}
.loading{position:absolute;inset:0;display:grid;place-items:center;color:var(--muted);pointer-events:none}
</style></head><body>
<header><h1>Gait explorer</h1><span class="hint"><span class="l">left</span> / <span class="r">right</span> side &middot; yellow = centre of mass &middot; drag to rotate (both views), scroll to zoom, space to play</span>
<span class="hint" style="margin-left:auto">Data: <a style="color:inherit" href="https://doi.org/10.1038/s41597-023-02767-y" target="_blank" rel="noopener">Van Criekinge et al., Sci Data 2023</a></span></header>
<div id="views"></div>
<footer><button id="play">Play</button><input id="scrub" type="range" min="0" max="1000" value="0">
<span id="clock"></span><label><input id="sync" type="checkbox" checked> align by stride (normalised time)</label>
<label><input id="follow" type="checkbox" checked> follow walker</label>
<label><input id="trail" type="checkbox" checked> CoM trail</label>
<label>list subjects by <select id="order"><option value="id">number</option><option value="speed">walking speed</option></select></label>
<select id="speed"><option value="0.25">0.25x</option><option value="0.5">0.5x</option><option value="1" selected>1x</option><option value="2">2x</option></select></footer>
<script>
const INDEX = __INDEX__;
const BY = Object.fromEntries(INDEX.map(s => [s.subject, s]));
let yaw = -0.6, pitch = 0.2, playing = false, clockT = 0, lastTs = 0;
const views = [];

function loadTrial(key){
  return new Promise((ok, fail) => {
    if (window.TRIALS && TRIALS[key]) return ok(TRIALS[key]);
    const s = document.createElement('script'); s.src = 'data/' + key + '.js';
    s.onload = () => ok(TRIALS[key]); s.onerror = fail; document.head.appendChild(s);
  });
}

function makeView(defaultGroup, defaultSubject){
  const el = document.createElement('div'); el.className = 'view';
  el.innerHTML = `<div class="ctl"><select class="grp"><option value="healthy">Healthy adults</option><option value="stroke">Stroke survivors</option></select>
    <select class="sub"></select><select class="tri"></select><button class="prev" title="previous subject">&larr;</button><button class="next" title="next subject">&rarr;</button></div>
    <div class="facts"></div><canvas></canvas><div class="ev"></div><div class="loading"></div>`;
  document.getElementById('views').appendChild(el);
  const v = {el, cv: el.querySelector('canvas'), grp: el.querySelector('.grp'), sub: el.querySelector('.sub'),
             tri: el.querySelector('.tri'), facts: el.querySelector('.facts'), ev: el.querySelector('.ev'),
             loading: el.querySelector('.loading'), D: null, zoom: 1};
  v.cx = v.cv.getContext('2d');
  const fillSubjects = () => {
    const keep = v.sub.value;
    let list = INDEX.filter(s => s.group === v.grp.value);
    if (document.getElementById('order').value === 'speed')
      list = [...list].sort((a, b) => (a.speed_m_s ?? 9) - (b.speed_m_s ?? 9));
    v.sub.innerHTML = list.map(s => `<option value="${s.subject}">${s.subject}${s.speed_m_s ? ' · ' + s.speed_m_s + ' m/s' : ''}</option>`).join('');
    if (list.some(s => s.subject === keep)) v.sub.value = keep;
  };
  v.fillSubjects = fillSubjects;
  const fillTrials = () => {
    const s = BY[v.sub.value]; v.tri.innerHTML = s.trials.map(t => `<option value="${t.key}">${t.name}</option>`).join('');
    showFacts(v, s); choose();
  };
  const choose = async () => {
    v.loading.textContent = 'loading…'; v.D = null; draw(v);
    try { v.D = await loadTrial(v.tri.value); } catch(e) { v.loading.textContent = 'could not load ' + v.tri.value; return; }
    if (v.D.floor === undefined) {  // floor height: low percentile of all marker heights
      const zs = []; v.D.frames.forEach(fr => fr.forEach(p => { if (p && p[2] !== null) zs.push(p[2]); }));
      zs.sort((a, b) => a - b); v.D.floor = zs[Math.floor(zs.length * 0.01)] ?? -950;
    }
    v.loading.textContent = ''; draw(v);
  };
  const step = d => { const opts = [...v.sub.options]; const i = opts.findIndex(o => o.value === v.sub.value);
    v.sub.value = opts[(i + d + opts.length) % opts.length].value; fillTrials(); };
  v.grp.onchange = () => { fillSubjects(); fillTrials(); };
  v.sub.onchange = fillTrials; v.tri.onchange = choose;
  el.querySelector('.prev').onclick = () => step(-1); el.querySelector('.next').onclick = () => step(1);
  v.grp.value = defaultGroup; fillSubjects(); if (defaultSubject && BY[defaultSubject]) v.sub.value = defaultSubject; fillTrials();
  let drag = null;
  v.cv.onpointerdown = e => { drag = [e.clientX, e.clientY, yaw, pitch]; v.cv.setPointerCapture(e.pointerId); };
  v.cv.onpointerup = () => drag = null;
  v.cv.onpointermove = e => { if (!drag) return; yaw = drag[2] + (e.clientX - drag[0]) * 0.01;
    pitch = Math.max(-1.4, Math.min(1.4, drag[3] + (e.clientY - drag[1]) * 0.01)); views.forEach(draw); };
  v.cv.onwheel = e => { e.preventDefault(); v.zoom *= Math.exp(-e.deltaY * 0.001); draw(v); };
  views.push(v); return v;
}

function showFacts(v, s){
  const f = [];
  f.push(`<span class="tag ${s.group}">${s.group === 'stroke' ? 'stroke survivor' : 'healthy adult'}</span>`);
  if (s.height_m) f.push(`height <b>${s.height_m} m</b>`);
  if (s.mass_kg) f.push(`mass <b>${s.mass_kg} kg</b>`);
  if (s.speed_m_s) f.push(`speed <b>${s.speed_m_s} m/s</b>`);
  if (s.cadence) f.push(`cadence <b>${s.cadence}</b> steps/min`);
  if (s.stance_L && s.stance_R) f.push(`stance L/R <b>${s.stance_L}% / ${s.stance_R}%</b>`);
  if (s.emg === false) f.push(`<span class="tag">no usable EMG</span>`);
  if (s.assisted) f.push(`<span class="tag warn">held therapist's hand</span>`);
  v.facts.innerHTML = f.map(x => x.startsWith('<span') ? x : `<span>${x}</span>`).join('');
}

function proj(v, p){
  if (!p || p[0] === null) return null;
  const o = v.origin || [0, 0, 0];
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const px = p[0] - o[0], py = p[1] - o[1], z = p[2] - o[2];
  const x = px*cy - py*sy, y = px*sy + py*cy;
  const yy = y*cp + z*sp, zz = -y*sp + z*cp;
  const s = v.zoom * Math.min(v.cv.width, v.cv.height) / 2600, d = 6000 / (6000 + yy);
  return [v.cv.width/2 + x*s*d, v.cv.height*0.5 - zz*s*d, yy];
}
const colour = n => n[0] === 'L' ? getComputedStyle(document.body).getPropertyValue('--l') : n[0] === 'R' ? getComputedStyle(document.body).getPropertyValue('--r') : '#c8d0da';

// Map the shared clock to a frame in each view. Synced mode: one stride of each subject
// takes the same time, so different walking speeds can be compared phase by phase.
function frameOf(v){
  const D = v.D; if (!D) return 0;
  const n = D.frames.length;
  if (!document.getElementById('sync').checked) return Math.min(n - 1, Math.floor(clockT * D.rate) % n);
  const fs = D.events.filter(e => e.label === 'Foot Strike' && e.context === 'Right').map(e => Math.round((e.time - (D.first_frame - 1) / 100) * D.rate));
  const ok = fs.filter(f => f >= 0 && f < n);
  if (ok.length >= 2) {
    const strides = ok.length - 1, phase = (clockT / 1.1) % strides; // 1.1 s per stride on screen
    const i = Math.floor(phase), u = phase - i;
    return Math.round(ok[i] + u * (ok[i + 1] - ok[i]));
  }
  return Math.min(n - 1, Math.floor(clockT * D.rate) % n);
}

function draw(v){
  const cv = v.cv, cx = v.cx;
  const w = cv.clientWidth * devicePixelRatio, h = cv.clientHeight * devicePixelRatio;
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
  cx.clearRect(0, 0, w, h);
  const D = v.D, f = D ? frameOf(v) : 0;
  // Camera: follow the walker's centre of mass (horizontally) unless switched off.
  const c = D && D.com && D.com[f] && D.com[f][0] !== null ? D.com[f] : null;
  const fz = D ? D.floor : -950;
  v.origin = document.getElementById('follow').checked && c ? [c[0], c[1], fz + 900] : [0, 0, fz + 900];
  cx.strokeStyle = '#222c35'; cx.lineWidth = 1;
  const gx = Math.round(v.origin[0] / 500) * 500, gy = Math.round(v.origin[1] / 500) * 500;
  for (let g = -3000; g <= 3000; g += 500) { line(v, [gx + g, gy - 1500, fz], [gx + g, gy + 1500, fz]); }
  for (let g = -1500; g <= 1500; g += 500) { line(v, [gx - 3000, gy + g, fz], [gx + 3000, gy + g, fz]); }
  if (!D) return;
  const P = D.frames[f].map(p => proj(v, p)), lw = 3 * devicePixelRatio;
  if (D.com && document.getElementById('trail').checked) {
    cx.strokeStyle = '#e5c07b88'; cx.lineWidth = lw * 0.6; cx.beginPath(); let st = false;
    for (let i = 0; i <= f; i++) { const q = proj(v, D.com[i]); if (!q) continue; st ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1]); st = true; }
    cx.stroke();
  }
  const segs = D.segments.map(([a, b]) => [a, b, (P[a] && P[b]) ? (P[a][2] + P[b][2]) / 2 : 0]).sort((p, q) => q[2] - p[2]);
  cx.lineCap = 'round';
  for (const [a, b] of segs) { if (!P[a] || !P[b]) continue;
    const na = D.names[a], nb = D.names[b];
    cx.strokeStyle = colour(na[0] === nb[0] ? na : 'C'); cx.lineWidth = lw;
    cx.beginPath(); cx.moveTo(P[a][0], P[a][1]); cx.lineTo(P[b][0], P[b][1]); cx.stroke(); }
  if (D.com) { const q = proj(v, D.com[f]); if (q) { cx.fillStyle = '#e5c07b'; cx.beginPath(); cx.arc(q[0], q[1], lw * 1.6, 0, 7); cx.fill(); } }
  const tabs = (D.first_frame - 1) / 100 + f / D.rate;
  v.ev.innerHTML = D.events.filter(e => Math.abs(e.time - tabs) < 0.06)
    .map(e => `<span class="${e.context[0] === 'L' ? 'l' : 'r'}">${e.context} ${e.label}</span>`).join(' &middot; ');
}
function line(v, a, b){ const p = proj(v, a), q = proj(v, b); if (!p || !q) return; v.cx.beginPath(); v.cx.moveTo(p[0], p[1]); v.cx.lineTo(q[0], q[1]); v.cx.stroke(); }

function tick(ts){
  if (!playing) return;
  const dt = lastTs ? (ts - lastTs) / 1000 : 0; lastTs = ts;
  clockT += dt * +document.getElementById('speed').value;
  document.getElementById('scrub').value = Math.round((clockT % 10) * 100);
  document.getElementById('clock').textContent = clockT.toFixed(2) + ' s';
  views.forEach(draw); requestAnimationFrame(tick);
}
function toggle(){ playing = !playing; lastTs = 0; document.getElementById('play').textContent = playing ? 'Pause' : 'Play'; if (playing) requestAnimationFrame(tick); }
document.getElementById('play').onclick = toggle;
document.getElementById('scrub').oninput = e => { clockT = e.target.value / 100; document.getElementById('clock').textContent = clockT.toFixed(2) + ' s'; views.forEach(draw); };
['sync', 'trail', 'follow'].forEach(id => document.getElementById(id).onchange = () => views.forEach(draw));
document.getElementById('order').onchange = () => views.forEach(v => v.fillSubjects());
addEventListener('keydown', e => { if (e.code === 'Space' && e.target.tagName !== 'SELECT') { e.preventDefault(); toggle(); } });
addEventListener('resize', () => views.forEach(draw));
makeView('healthy', 'SUBJ001'); makeView('stroke', 'TVC03');
</script></body></html>"""


def main(argv=None):
    argv = argv or sys.argv[1:]
    step = int(argv[argv.index("--step") + 1]) if "--step" in argv else 2
    pos = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--step")]
    root = Path(pos[0]) if pos else Path(".")
    out = Path(pos[1]) if len(pos) > 1 else root / "viz" / "explorer"
    print(build(root, out, step, page_only="--page-only" in argv))


if __name__ == "__main__":
    main()
