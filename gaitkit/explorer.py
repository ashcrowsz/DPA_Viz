"""Gait explorer website: compare any two subjects walking in 3D, with metrics, curves,
plain-language readings, a population view and a guide.

Usage:  python -m gaitkit.explorer [DATA_ROOT] [OUT_DIR] [--step 2] [--page-only]
Needs inventory/ (gaitkit.inventory, gaitkit.subjects) and processed/ (gaitkit.pipeline).
Writes OUT_DIR/index.html, OUT_DIR/data/<trial>.js (3D frames, one per walking trial) and
OUT_DIR/data/S_<subject>.js (metrics, readings and mean curves). Files load on demand,
so the site is static and also works straight from disk.
--page-only rewrites index.html and the subject files but keeps the 3D trial files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .inventory import is_static, subject_id
from .summaries import CURVES, METRICS, build_payloads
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


def _num(v, nd=3):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return None
    return round(float(v), nd)


def subject_info(root: Path) -> dict:
    info = {}
    anth = root / "inventory" / "subjects_anthropometrics.csv"
    if anth.exists():
        for r in pd.read_csv(anth).itertuples():
            info[r.subject] = {"mass_kg": _num(r.Bodymass, 1),
                               "height_m": _num(r.Height / 1000 if pd.notna(r.Height) else None, 2)}
    subj = root / "inventory" / "subjects.csv"
    if subj.exists():
        for r in pd.read_csv(subj).itertuples():
            info.setdefault(r.subject, {})["emg"] = bool(r.has_emg)
    return info


def build(root: Path, out: Path, step: int = 2, page_only: bool = False) -> Path:
    (out / "data").mkdir(parents=True, exist_ok=True)
    info = subject_info(root)
    df, ref, per_subject = build_payloads(root / "processed")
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
            if not trials:
                continue
            ps = per_subject.get(subj)
            entry = {"subject": subj, "group": group, "trials": trials, **info.get(subj, {})}
            if ps:
                m = ps["metrics"]
                # Compact numbers for lists and the population plot (sided metrics: mean of sides).
                pop = {}
                for k, (_, _, nd, sided) in METRICS.items():
                    if sided:
                        vals = [m.get(f"{k}_{s}") for s in "LR" if m.get(f"{k}_{s}") is not None]
                        pop[k] = _num(sum(vals) / len(vals), nd + 1) if vals else None
                    else:
                        pop[k] = _num(m.get(k), nd + 1)
                pop["stance_asym"] = (_num(abs(m["stance_L"] - m["stance_R"]), 1)
                                      if m.get("stance_L") is not None and m.get("stance_R") is not None else None)
                entry["m"] = pop
                entry["flags"] = sum(f["level"] == "flag" for f in ps["findings"])
                payload = {**ps, "info": info.get(subj, {})}
                (out / "data" / f"S_{subj}.js").write_text(
                    "window.SUBJ=window.SUBJ||{};window.SUBJ[" + json.dumps(subj) + "]=" +
                    json.dumps(payload, separators=(",", ":"), allow_nan=False) + ";", encoding="utf-8")
            index.append(entry)
        print(f"{group}: done")
    index.sort(key=lambda s: (s["group"], int("".join(ch for ch in s["subject"] if ch.isdigit()))))
    meta = {"metrics": {k: {"label": v[0], "unit": v[1], "nd": v[2], "sided": v[3]} for k, v in METRICS.items()},
            "curves": [{"key": c[0], "label": c[2], "unit": c[3], "kinetic": c[4]} for c in CURVES]}
    meta["metrics"]["stance_asym"] = {"label": "Stance asymmetry (|L - R|)", "unit": "% of stride", "nd": 1, "sided": False}
    counts = {"healthy": int((df.group == "healthy").sum()), "stroke": int((df.group == "stroke").sum()),
              "strides": int(df.n_strides.sum()), "clean": int(df.n_clean.sum())}
    html = (PAGE.replace("__INDEX__", json.dumps(index, separators=(",", ":")))
                .replace("__REF__", json.dumps(ref, separators=(",", ":")))
                .replace("__META__", json.dumps(meta, separators=(",", ":")))
                .replace("__COUNTS__", json.dumps(counts)))
    (out / "index.html").write_text(html, encoding="utf-8")
    return out / "index.html"


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gait explorer: healthy adults and stroke survivors</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
/* Design tokens follow Astryx naming (color / spacing / radius / shadow); dark values are our own. */
:root{color-scheme:dark;
 --font-family-body:'Figtree',system-ui,-apple-system,'Segoe UI',sans-serif;
 --spacing-1:4px;--spacing-2:8px;--spacing-3:12px;--spacing-4:16px;--spacing-5:20px;--spacing-6:24px;--spacing-8:32px;
 --radius-inner:6px;--radius-element:9px;--radius-container:14px;
 --color-background-body:#0a0c0f;--color-background-surface:#111418;--color-background-card:#161a1f;--color-background-hover:#1d2229;
 --color-border:#20252c;--color-border-emphasized:#2f3640;
 --color-text-primary:#eceff3;--color-text-secondary:#8d96a2;--color-text-tertiary:#5f6873;
 --color-accent:#8fb4ff;--color-success:#4cc38a;--color-warning:#e6b450;--color-error:#f2836f;
 --shadow-low:0 1px 2px rgba(0,0,0,.4);--shadow-med:0 8px 24px rgba(0,0,0,.45);--shadow-high:0 18px 48px rgba(0,0,0,.55);
 --l:#74a9ff;--r:#f4907e;
 /* aliases used by page scripts */
 --bg:var(--color-background-body);--panel:var(--color-background-surface);--panel2:var(--color-background-card);--line:var(--color-border);
 --text:var(--color-text-primary);--muted:var(--color-text-secondary);--ok:var(--color-success);--note:var(--color-warning);--flag:var(--color-error)}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--color-background-body);color:var(--color-text-primary);font:14px/1.5 var(--font-family-body);-webkit-font-smoothing:antialiased}
a{color:var(--color-accent);text-decoration:none}a:hover{text-decoration:underline}
body{display:flex;flex-direction:column}
/* header */
header{display:flex;align-items:center;gap:var(--spacing-6);padding:var(--spacing-3) var(--spacing-6);border-bottom:1px solid var(--color-border)}
.brand{display:flex;flex-direction:column;line-height:1.2}
.brand h1{font-size:16px;margin:0;font-weight:700;letter-spacing:-.01em}
.brand span{color:var(--color-text-secondary);font-size:12px}
.seg{display:inline-flex;gap:2px;padding:3px;background:var(--color-background-surface);border:1px solid var(--color-border);border-radius:var(--radius-element)}
.seg button{background:none;border:0;color:var(--color-text-secondary);padding:5px 14px;border-radius:var(--radius-inner);cursor:pointer;font:500 13px var(--font-family-body);transition:background .15s,color .15s}
.seg button:hover{color:var(--color-text-primary)}
.seg button.on{background:var(--color-background-hover);color:var(--color-text-primary);box-shadow:var(--shadow-low)}
.credit{margin-left:auto;color:var(--color-text-tertiary);font-size:12px}
main{flex:1;min-height:0;position:relative}
section{position:absolute;inset:0;display:none}section.on{display:flex}
/* controls */
select,button.b{appearance:none;-webkit-appearance:none;background:var(--color-background-card);color:var(--color-text-primary);border:1px solid var(--color-border-emphasized);
 border-radius:var(--radius-inner);padding:6px 10px;font:500 13px var(--font-family-body);cursor:pointer}
select{padding-right:28px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%238d96a2' fill='none' stroke-width='1.5'/%3E%3C/svg%3E");
 background-repeat:no-repeat;background-position:right 10px center}
select:hover,button.b:hover{border-color:var(--color-text-tertiary)}
select:focus-visible,button:focus-visible{outline:2px solid var(--color-accent);outline-offset:1px}
button.ghost{background:none;border-color:transparent;color:var(--color-text-secondary);padding:6px 9px}
button.ghost:hover{background:var(--color-background-hover);color:var(--color-text-primary)}
button.primary{background:var(--color-text-primary);color:var(--color-background-body);border-color:transparent;font-weight:600;min-width:76px}
button.primary:hover{background:#fff}
/* compare */
#compare{flex-direction:column}
#views{flex:1;min-height:0;display:grid;grid-template-columns:1fr 1fr;gap:var(--spacing-4);padding:var(--spacing-4) var(--spacing-4) 0}
.view{background:var(--color-background-surface);border:1px solid var(--color-border);border-radius:var(--radius-container);display:flex;flex-direction:column;min-width:0;min-height:0;overflow:hidden}
.ctl{display:flex;flex-wrap:wrap;gap:var(--spacing-2);align-items:center;padding:var(--spacing-3) var(--spacing-3) var(--spacing-2)}
.ctl .sub{font-weight:600}
.ctl .sp{flex:1}
.facts{display:flex;flex-wrap:wrap;gap:var(--spacing-1) var(--spacing-4);padding:0 var(--spacing-4) var(--spacing-3);color:var(--color-text-secondary);font-size:12.5px}
.facts b{color:var(--color-text-primary);font-weight:600}
.tag{padding:1px 8px;border-radius:99px;background:var(--color-background-hover);color:var(--color-text-primary);font-size:11.5px;font-weight:500}
.tag.stroke{background:rgba(242,131,111,.14);color:var(--color-error)}.tag.healthy{background:rgba(116,169,255,.14);color:var(--l)}.tag.warn{background:rgba(230,180,80,.14);color:var(--color-warning)}
.stage{position:relative;flex:1 1 52%;min-height:220px;background:radial-gradient(120% 90% at 50% 35%,#151a20 0,#0c0f12 70%);border-top:1px solid var(--color-border);border-bottom:1px solid var(--color-border)}
.stage canvas{position:absolute;inset:0;width:100%;height:100%;cursor:grab;touch-action:none}
.stage canvas:active{cursor:grabbing}
.stage .tri{position:absolute;right:var(--spacing-3);top:var(--spacing-3);font-size:12px;padding:4px 26px 4px 8px;background-color:rgba(17,20,24,.8);backdrop-filter:blur(6px)}
.ev{position:absolute;left:var(--spacing-4);bottom:var(--spacing-3);font-size:12px;font-weight:500}.l{color:var(--l)}.r{color:var(--r)}
.loading{position:absolute;inset:0;display:grid;place-items:center;color:var(--color-text-secondary);pointer-events:none}
.subtabs{margin:var(--spacing-3) var(--spacing-3) 0;align-self:flex-start}
.pane{flex:1 1 48%;min-height:0;overflow:auto;padding:var(--spacing-3) var(--spacing-4) var(--spacing-4)}
.find{display:flex;gap:var(--spacing-3);margin:0 0 var(--spacing-2);align-items:flex-start;line-height:1.5}
.dot{flex:0 0 8px;width:8px;height:8px;border-radius:50%;margin-top:7px}.dot.ok{background:var(--color-success)}.dot.note{background:var(--color-warning)}.dot.flag{background:var(--color-error)}
.legend .dot{display:inline-block;margin:0 4px 0 0;vertical-align:middle}
.disclaim{color:var(--color-text-tertiary);font-size:12px;margin-top:var(--spacing-4);line-height:1.5}
table.mt{width:100%;border-collapse:collapse;font-size:13px}
table.mt th{text-align:left;color:var(--color-text-tertiary);font-weight:500;font-size:11.5px;text-transform:uppercase;letter-spacing:.04em;padding:var(--spacing-2) var(--spacing-1);border-bottom:1px solid var(--color-border)}
table.mt td{padding:var(--spacing-2) var(--spacing-1);border-bottom:1px solid var(--color-border);vertical-align:middle}
table.mt td span{font-size:12px}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.zbar{position:relative;height:6px;width:110px;background:linear-gradient(90deg,rgba(242,131,111,.25) 0 16.6%,var(--color-background-hover) 16.6% 83.3%,rgba(242,131,111,.25) 83.3%);border-radius:99px}
.zbar i{position:absolute;top:-3px;width:4px;height:12px;border-radius:2px}
.zbar .mid{position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:var(--color-text-tertiary)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:var(--spacing-3)}
.chart{background:var(--color-background-card);border:1px solid var(--color-border);border-radius:var(--radius-element);padding:var(--spacing-2) var(--spacing-3)}
.chart h4{margin:0 0 2px;font-size:12.5px;font-weight:600}.chart .u{color:var(--color-text-tertiary);font-weight:400}
.chart svg{display:block;width:100%;height:116px}
.legend{display:flex;gap:var(--spacing-4);color:var(--color-text-secondary);font-size:12px;margin-bottom:var(--spacing-3);flex-wrap:wrap}
.sw{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:5px;border-radius:2px}
/* transport bar */
.transport{display:flex;align-items:center;gap:var(--spacing-3);margin:var(--spacing-4);padding:var(--spacing-2) var(--spacing-3);background:var(--color-background-surface);
 border:1px solid var(--color-border);border-radius:var(--radius-container);box-shadow:var(--shadow-med);flex-wrap:wrap}
.transport input[type=range]{flex:1;min-width:120px;accent-color:var(--color-text-primary)}
#clock{font-variant-numeric:tabular-nums;width:58px;color:var(--color-text-secondary);font-size:12.5px}
details.opts{position:relative}
details.opts summary{list-style:none;cursor:pointer;color:var(--color-text-secondary);padding:6px 10px;border-radius:var(--radius-inner);font-weight:500;font-size:13px}
details.opts summary::-webkit-details-marker{display:none}
details.opts summary:hover,details.opts[open] summary{background:var(--color-background-hover);color:var(--color-text-primary)}
.menu{position:absolute;right:0;bottom:calc(100% + 10px);z-index:5;width:250px;padding:var(--spacing-3);display:grid;gap:var(--spacing-3);
 background:var(--color-background-card);border:1px solid var(--color-border-emphasized);border-radius:var(--radius-element);box-shadow:var(--shadow-high)}
.menu label{display:flex;align-items:center;gap:var(--spacing-2);font-size:13px}
.menu label.row{justify-content:space-between}
.menu input[type=checkbox]{accent-color:var(--color-accent);width:15px;height:15px}
.menu hr{border:0;border-top:1px solid var(--color-border);margin:0}
/* population */
#population{padding:var(--spacing-6);gap:var(--spacing-6);overflow:auto}
#popChart{flex:1 1 640px;min-width:320px}#popSide{flex:0 1 320px;min-width:260px}
#popChart svg{width:100%;height:auto;background:var(--color-background-surface);border:1px solid var(--color-border);border-radius:var(--radius-container)}
.axes{display:flex;gap:var(--spacing-3);flex-wrap:wrap;margin-bottom:var(--spacing-4);align-items:center;color:var(--color-text-secondary);font-size:13px}
.axes label{display:flex;gap:var(--spacing-2);align-items:center}
.card{background:var(--color-background-surface);border:1px solid var(--color-border);border-radius:var(--radius-container);padding:var(--spacing-4);margin-bottom:var(--spacing-3)}
.card h3{margin:0 0 var(--spacing-2);font-size:13.5px;font-weight:600}
.card p{line-height:1.5}
.statrow{display:flex;justify-content:space-between;gap:var(--spacing-3);padding:5px 0;border-bottom:1px solid var(--color-border);font-size:13px}
.statrow:last-of-type{border-bottom:0}
.statrow span:first-child{color:var(--color-text-secondary)}
/* guide */
#guide{overflow:auto;justify-content:center}
#guide article{max-width:760px;padding:var(--spacing-8) var(--spacing-6) 80px}
#guide h2{font-size:28px;line-height:1.2;letter-spacing:-.02em;margin:var(--spacing-4) 0 var(--spacing-3)}
#guide h3{font-size:17px;margin:var(--spacing-8) 0 var(--spacing-2);letter-spacing:-.01em}
#guide p,#guide li,#guide dd{color:#c4cbd4;line-height:1.65}
#guide li{margin-bottom:4px}
#guide dt{font-weight:600;margin-top:var(--spacing-4)}#guide dd{margin:2px 0 0}
.phase{display:flex;height:38px;border-radius:var(--radius-element);overflow:hidden;margin:var(--spacing-3) 0 var(--spacing-1);font-size:12.5px;font-weight:500}
.phase div{display:grid;place-items:center}
@media (max-width:900px){header{gap:var(--spacing-3);padding:var(--spacing-3) var(--spacing-4);flex-wrap:wrap}.credit{margin-left:0;width:100%}
 #compare{overflow:auto}#views{flex:none;grid-template-columns:1fr;padding:var(--spacing-3) var(--spacing-3) 0;gap:var(--spacing-3)}
 .view{min-height:auto}.stage{flex:0 0 320px}.pane{flex:none;overflow:visible}
 .transport{position:sticky;bottom:0;margin:var(--spacing-3);z-index:3}#population{padding:var(--spacing-3)}}
</style></head><body>
<header><div class="brand"><h1>Gait explorer</h1><span>138 healthy adults &middot; 50 stroke survivors</span></div>
<nav class="seg"><button data-s="compare" class="on">Compare</button><button data-s="population">Population</button><button data-s="guide">Guide</button></nav>
<span class="credit">Data: <a href="https://doi.org/10.1038/s41597-023-02767-y" target="_blank" rel="noopener">Van Criekinge et al., Scientific Data 2023</a> &middot; not for clinical use</span></header>
<main>
<section id="compare" class="on">
 <div id="views"></div>
 <div class="transport"><button class="b primary" id="play">Play</button><input id="scrub" type="range" min="0" max="1000" value="0" aria-label="time"><span id="clock">0.00 s</span>
  <div class="seg" id="mode" title="How each person is drawn"><button data-m="body" class="on">Body</button><button data-m="skeleton">Skeleton</button><button data-m="both">Both</button></div>
  <details class="opts"><summary>Options</summary><div class="menu">
   <label title="Each subject's stride takes the same time on screen, so slow and fast walkers line up phase by phase"><input id="sync" type="checkbox" checked> Align by stride</label>
   <label><input id="follow" type="checkbox" checked> Follow walker</label>
   <label><input id="trail" type="checkbox" checked> Centre-of-mass trail</label><hr>
   <label class="row">Playback speed <select id="speed"><option value="0.25">0.25x</option><option value="0.5">0.5x</option><option value="1" selected>1x</option><option value="2">2x</option></select></label>
   <label class="row">List people by <select id="order"><option value="id">number</option><option value="speed">walking speed</option><option value="flags">most findings</option></select></label>
  </div></details></div>
</section>
<section id="population">
 <div id="popChart"><div class="axes">
  <label>X <select id="ax"></select></label><label>Y <select id="ay"></select></label>
  <label>Click loads into <select id="target"><option value="0">left panel</option><option value="1" selected>right panel</option></select></label></div>
  <svg id="scatter" viewBox="0 0 760 520"></svg>
  <div class="legend" style="margin-top:var(--spacing-3)"><span><span class="sw" style="background:#74a9ff;height:9px;width:9px;border-radius:50%"></span>healthy adult</span>
  <span><span class="sw" style="background:#f4907e;height:9px;width:9px;border-radius:50%"></span>stroke survivor</span>
  <span>shaded band: middle 90% of healthy adults on the X measure</span></div></div>
 <div id="popSide"></div>
</section>
<section id="guide"><article id="guideText"></article></section>
</main>
<script>
const INDEX = __INDEX__, REF = __REF__, META = __META__, COUNTS = __COUNTS__;
const BY = Object.fromEntries(INDEX.map(s => [s.subject, s]));
const css = n => getComputedStyle(document.body).getPropertyValue(n).trim();
let yaw = -0.6, pitch = 0.2, playing = false, clockT = 0, lastTs = 0;
const views = [];
const fmt = (v, nd) => v === null || v === undefined || Number.isNaN(v) ? '–' : Number(v).toFixed(nd);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

// ---------- tabs
document.querySelectorAll('nav button').forEach(b => b.onclick = () => showSection(b.dataset.s));
function showSection(id){
  document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x.dataset.s === id));
  document.querySelectorAll('main section').forEach(x => x.classList.toggle('on', x.id === id));
  if (id === 'compare') views.forEach(draw);
  if (id === 'population') drawScatter();
}

// ---------- loading on demand (script tags work from disk and from any static host)
function loadScript(src, get){
  return new Promise((ok, fail) => {
    const have = get(); if (have) return ok(have);
    const s = document.createElement('script'); s.src = src;
    s.onload = () => ok(get()); s.onerror = fail; document.head.appendChild(s);
  });
}
const loadTrial = key => loadScript('data/' + key + '.js', () => window.TRIALS && TRIALS[key]);
const loadSubject = id => loadScript('data/S_' + id + '.js', () => window.SUBJ && SUBJ[id]);

// ---------- compare views
function makeView(defaultGroup, defaultSubject){
  const el = document.createElement('div'); el.className = 'view';
  el.innerHTML = `<div class="ctl"><select class="grp" aria-label="group"><option value="healthy">Healthy adults</option><option value="stroke">Stroke survivors</option></select>
    <select class="sub" aria-label="person"></select><span class="sp"></span>
    <button class="b ghost prev" title="previous person" aria-label="previous person">&#8249;</button><button class="b ghost next" title="next person" aria-label="next person">&#8250;</button></div>
    <div class="facts"></div>
    <div class="stage"><canvas></canvas><select class="tri" title="walking trial" aria-label="walking trial"></select><div class="ev"></div><div class="loading"></div></div>
    <div class="seg subtabs"><button data-p="read" class="on">Reading</button><button data-p="metrics">Metrics</button><button data-p="curves">Curves</button></div>
    <div class="pane"></div>`;
  document.getElementById('views').appendChild(el);
  const v = {el, cv: el.querySelector('canvas'), grp: el.querySelector('.grp'), sub: el.querySelector('.sub'),
             tri: el.querySelector('.tri'), facts: el.querySelector('.facts'), ev: el.querySelector('.ev'),
             loading: el.querySelector('.loading'), pane: el.querySelector('.pane'), D: null, S: null, zoom: 1.45, tab: 'read'};
  v.cx = v.cv.getContext('2d');
  v.fillSubjects = () => {
    const keep = v.sub.value; let list = INDEX.filter(s => s.group === v.grp.value);
    const o = document.getElementById('order').value;
    if (o === 'speed') list = [...list].sort((a, b) => ((a.m||{}).speed ?? 9) - ((b.m||{}).speed ?? 9));
    if (o === 'flags') list = [...list].sort((a, b) => (b.flags ?? 0) - (a.flags ?? 0));
    v.sub.innerHTML = list.map(s => `<option value="${s.subject}">${s.subject}${s.m && s.m.speed ? ' · ' + s.m.speed.toFixed(2) + ' m/s' : ''}</option>`).join('');
    if (list.some(s => s.subject === keep)) v.sub.value = keep;
  };
  v.select = async (id) => {
    const s = BY[id]; if (!s) return;
    if (v.grp.value !== s.group) { v.grp.value = s.group; v.fillSubjects(); }
    v.sub.value = id;
    v.tri.innerHTML = s.trials.map(t => `<option value="${t.key}">${t.name}</option>`).join('');
    showFacts(v, s); v.S = null; renderPane(v); chooseTrial(v);
    try { v.S = await loadSubject(id); } catch (e) { v.S = null; }
    renderPane(v);
  };
  const step = d => { const o = [...v.sub.options]; const i = o.findIndex(x => x.value === v.sub.value); v.select(o[(i + d + o.length) % o.length].value); };
  v.grp.onchange = () => { v.fillSubjects(); v.select(v.sub.options[0].value); };
  v.sub.onchange = () => v.select(v.sub.value);
  v.tri.onchange = () => chooseTrial(v);
  el.querySelector('.prev').onclick = () => step(-1); el.querySelector('.next').onclick = () => step(1);
  el.querySelectorAll('.subtabs button').forEach(b => b.onclick = () => {
    v.tab = b.dataset.p; el.querySelectorAll('.subtabs button').forEach(x => x.classList.toggle('on', x === b)); renderPane(v); });
  let drag = null;
  v.cv.onpointerdown = e => { drag = [e.clientX, e.clientY, yaw, pitch]; v.cv.setPointerCapture(e.pointerId); };
  v.cv.onpointerup = () => drag = null;
  v.cv.onpointermove = e => { if (!drag) return; yaw = drag[2] + (e.clientX - drag[0]) * 0.01;
    pitch = Math.max(-1.4, Math.min(1.4, drag[3] + (e.clientY - drag[1]) * 0.01)); views.forEach(draw); };
  v.cv.onwheel = e => { e.preventDefault(); v.zoom *= Math.exp(-e.deltaY * 0.001); draw(v); };
  v.grp.value = defaultGroup; v.fillSubjects();
  views.push(v); v.select(defaultSubject); return v;
}

async function chooseTrial(v){
  v.loading.textContent = 'loading…'; v.D = null; draw(v);
  try { v.D = await loadTrial(v.tri.value); } catch (e) { v.loading.textContent = 'could not load this trial'; return; }
  if (v.D.floor === undefined) {
    const zs = []; v.D.frames.forEach(fr => fr.forEach(p => { if (p && p[2] !== null) zs.push(p[2]); }));
    zs.sort((a, b) => a - b); v.D.floor = zs[Math.floor(zs.length * 0.01)] ?? -950;
    const t0 = (v.D.first_frame - 1) / 100;
    v.D.fs = {L: [], R: []};
    v.D.events.filter(e => e.label === 'Foot Strike').forEach(e => {
      const i = Math.round((e.time - t0) * v.D.rate); if (i >= 0 && i < v.D.frames.length) v.D.fs[e.context[0]].push(i); });
    v.D.fs.L.sort((a, b) => a - b); v.D.fs.R.sort((a, b) => a - b);
  }
  v.loading.textContent = ''; draw(v);
}

function showFacts(v, s){
  const f = [`<span class="tag ${s.group}">${s.group === 'stroke' ? 'stroke survivor' : 'healthy adult'}</span>`];
  if (s.height_m) f.push(`<span>height <b>${s.height_m} m</b></span>`);
  if (s.mass_kg) f.push(`<span>mass <b>${s.mass_kg} kg</b></span>`);
  if (s.m && s.m.speed) f.push(`<span>speed <b>${s.m.speed.toFixed(2)} m/s</b></span>`);
  if (s.m && s.m.cadence) f.push(`<span>cadence <b>${Math.round(s.m.cadence)}</b> steps/min</span>`);
  if (s.emg === false) f.push(`<span class="tag">no usable EMG</span>`);
  if (s.assisted) f.push(`<span class="tag warn">held therapist's hand</span>`);
  v.facts.innerHTML = f.join('');
}

// ---------- panes: reading, metrics, curves
function renderPane(v){
  const S = v.S, id = v.sub.value;
  if (!S) { v.pane.innerHTML = '<span style="color:var(--muted)">loading…</span>'; return; }
  if (v.tab === 'read') {
    v.pane.innerHTML = `<div class="legend"><span><span class="dot ok"></span> typical</span>
      <span><span class="dot note"></span> worth noting</span><span><span class="dot flag"></span> clearly different from healthy adults</span></div>` +
      S.findings.map(f => `<div class="find"><span class="dot ${f.level}"></span><div>${esc(f.text)}</div></div>`).join('') +
      `<div class="disclaim">Automatic description of one lab recording, compared with the ${COUNTS.healthy} healthy adults in this dataset (aged 21–86). It is not a clinical assessment.
       Which side a stroke affected isn't in the shared data, so "more affected side" is inferred from stance time. Based on ${S.metrics.n_strides} strides, ${S.metrics.n_clean} with a clean force-plate strike.</div>`;
  } else if (v.tab === 'metrics') {
    const rows = Object.entries(META.metrics).filter(([k]) => k !== 'stance_asym').map(([k, d]) => {
      const R = REF.metrics[k]; const m = S.metrics;
      const vals = d.sided ? [['L', m[k + '_L']], ['R', m[k + '_R']]] : [['', m[k]]];
      const shown = vals.map(([s, x]) => x === null || x === undefined ? '' : `${s ? `<span class="${s.toLowerCase()}">${s}</span> ` : ''}${fmt(x, d.nd)}`).filter(Boolean).join(' &nbsp; ') || '–';
      const marks = vals.filter(([, x]) => x !== null && x !== undefined).map(([s, x]) => {
        const z = Math.max(-3, Math.min(3, (x - R.mean) / (R.sd || 1)));
        const col = s === 'L' ? css('--l') : s === 'R' ? css('--r') : '#dde3ea';
        return `<i style="left:calc(${(z + 3) / 6 * 100}% - 1px);background:${col}" title="${s} ${fmt(x, d.nd)} (z = ${fmt((x - R.mean) / (R.sd || 1), 1)})"></i>`; }).join('');
      return `<tr><td>${d.label}<br><span style="color:var(--muted)">${d.unit}</span></td><td class="num">${shown}</td>
        <td class="num" style="color:var(--muted)">${fmt(R.mean, d.nd)} ± ${fmt(R.sd, d.nd)}</td><td><div class="zbar"><span class="mid"></span>${marks}</div></td></tr>`; }).join('');
    v.pane.innerHTML = `<table class="mt"><tr><th>Measure</th><th style="text-align:right">This person</th><th style="text-align:right">Healthy mean ± SD</th>
      <th title="Position within the healthy group, from 3 SD below to 3 SD above the mean. The red ends are more than 2 SD away.">vs healthy (−3 to +3 SD)</th></tr>${rows}</table>
      <div class="disclaim">Side-specific values: <span class="l">L</span> left, <span class="r">R</span> right. Kinetic measures (push-off power, ground force) need a clean force-plate strike and are blank without one.
      The healthy reference spans ages 21–86; age-matched comparison needs ages, which aren't in the files used here.</div>`;
  } else {
    v.pane.innerHTML = `<div class="legend"><span><span class="sw" style="background:var(--l)"></span>left leg</span><span><span class="sw" style="background:var(--r)"></span>right leg</span>
      <span><span class="sw" style="background:#56616d;height:9px"></span>healthy mean ± 1 SD</span><span>dashed line: current moment in the 3D view</span>
      <span>x axis: % of stride, from foot strike to the next strike of the same foot</span></div><div class="grid">` +
      META.curves.map((c, i) => `<div class="chart"><h4>${c.label} <span class="u">${c.unit}</span></h4><svg data-i="${i}" viewBox="0 0 240 120" preserveAspectRatio="none"></svg></div>`).join('') + '</div>';
    v.pane.querySelectorAll('svg').forEach(svg => drawCurve(v, svg, META.curves[+svg.dataset.i]));
  }
}

function drawCurve(v, svg, c){
  const W = 240, H = 120, pl = 26, pb = 14, pt = 4, pr = 4;
  const R = REF.curves[c.key], L = (v.S.curves.L || {})[c.key], Rt = (v.S.curves.R || {})[c.key];
  const all = [];
  if (R) R.mean.forEach((m, i) => { all.push(m - R.sd[i], m + R.sd[i]); });
  [L, Rt].forEach(a => a && a.forEach(x => all.push(x)));
  if (!all.length) { svg.innerHTML = `<text x="120" y="60" fill="#8a96a3" font-size="10" text-anchor="middle">no data</text>`; return; }
  let lo = Math.min(...all), hi = Math.max(...all); const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad;
  const X = i => pl + i / 100 * (W - pl - pr), Y = y => pt + (hi - y) / (hi - lo) * (H - pt - pb);
  const path = a => a.map((y, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(y).toFixed(1)}`).join('');
  let g = '';
  for (const t of niceTicks(lo, hi)) g += `<line x1="${pl}" x2="${W - pr}" y1="${Y(t)}" y2="${Y(t)}" stroke="#222c35"/><text x="${pl - 3}" y="${Y(t) + 3}" fill="#8a96a3" font-size="8" text-anchor="end">${+t.toFixed(2)}</text>`;
  for (const p of [0, 50, 100]) g += `<text x="${X(p)}" y="${H - 3}" fill="#8a96a3" font-size="8" text-anchor="middle">${p}%</text>`;
  if (R) {
    const up = R.mean.map((m, i) => m + R.sd[i]), dn = R.mean.map((m, i) => m - R.sd[i]);
    g += `<path d="${path(up)}L${[...dn].reverse().map((y, j) => `${X(100 - j).toFixed(1)},${Y(y).toFixed(1)}`).join('L')}Z" fill="#56616d" opacity=".35"/>`;
    g += `<path d="${path(R.mean)}" fill="none" stroke="#8a96a3" stroke-width="1" stroke-dasharray="2 2"/>`;
  }
  if (L) g += `<path d="${path(L)}" fill="none" stroke="${css('--l')}" stroke-width="1.6"/>`;
  if (Rt) g += `<path d="${path(Rt)}" fill="none" stroke="${css('--r')}" stroke-width="1.6"/>`;
  g += `<line class="curL" y1="${pt}" y2="${H - pb}" stroke="${css('--l')}" stroke-dasharray="3 2" opacity="0"/><line class="curR" y1="${pt}" y2="${H - pb}" stroke="${css('--r')}" stroke-dasharray="3 2" opacity="0"/>`;
  svg.innerHTML = g; svg._X = X;
}
function niceTicks(lo, hi){ const span = hi - lo, step0 = Math.pow(10, Math.floor(Math.log10(span / 3))); const step = [1, 2, 5, 10].map(m => m * step0).find(s => span / s <= 5);
  const out = []; for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) out.push(t); return out; }

// ---------- 3D
function proj(v, p){
  if (!p || p[0] === null) return null;
  const o = v.origin || [0, 0, 0];
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const px = p[0] - o[0], py = p[1] - o[1], z = p[2] - o[2];
  const x = px * cy - py * sy, y = px * sy + py * cy;
  const yy = y * cp + z * sp, zz = -y * sp + z * cp;
  const s = v.zoom * Math.min(v.cv.width, v.cv.height) / 2300, d = 6000 / (6000 + yy);
  return [v.cv.width / 2 + x * s * d, v.cv.height * 0.5 - zz * s * d, yy, s * d];
}
function frameOf(v){
  const D = v.D; if (!D) return 0; const n = D.frames.length;
  if (document.getElementById('sync').checked && D.fs.R.length >= 2) {
    const ok = D.fs.R, strides = ok.length - 1, phase = (clockT / 1.1) % strides, i = Math.floor(phase), u = phase - i;
    return Math.round(ok[i] + u * (ok[i + 1] - ok[i]));
  }
  return Math.min(n - 1, Math.floor(clockT * D.rate) % n);
}
function phaseOf(D, f, side){ // % of stride for this side at frame f, or null between recorded strides
  const fs = D.fs[side];
  for (let i = 0; i + 1 < fs.length; i++) if (f >= fs[i] && f < fs[i + 1]) return 100 * (f - fs[i]) / (fs[i + 1] - fs[i]);
  return null;
}

// ---------- body silhouette: rounded, tapered limbs around estimated joint centres
const MODE = () => document.querySelector('#mode button.on').dataset.m;
document.querySelectorAll('#mode button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#mode button').forEach(x => x.classList.toggle('on', x === b)); views.forEach(draw); });
const V = {
  ok: p => p && p[0] !== null && p[0] !== undefined,
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, k) => [a[0] * k, a[1] * k, a[2] * k], len: a => Math.hypot(a[0], a[1], a[2]),
  mid: (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2],
  toward: (a, b, mm) => { const d = V.sub(b, a), L = V.len(d) || 1; return V.add(a, V.mul(d, Math.min(mm, 0.4 * L) / L)); },
};
function bodyParts(D, fr){
  if (!D.idx) D.idx = Object.fromEntries(D.names.map((n, i) => [n, i]));
  const g = n => { const p = fr[D.idx[n]]; return V.ok(p) ? p : null; };
  const J = {}, parts = [];
  const LA = g('LASI'), RA = g('RASI');
  if (LA && RA) {  // hip joint centres: inside and below the pelvis markers
    const w = V.sub(RA, LA), pw = V.len(w);
    J.LH = V.add(V.add(LA, V.mul(w, 0.17)), [0, 0, -0.27 * pw]); J.RH = V.add(V.sub(RA, V.mul(w, 0.17)), [0, 0, -0.27 * pw]);
    J.pelvis = V.mid(J.LH, J.RH);
  }
  for (const s of 'LR') {  // knee and ankle markers sit on the outside of the joint
    const o = s === 'L' ? 'R' : 'L';
    const k = g(s + 'KNE'), ko = g(o + 'KNE'), a = g(s + 'ANK'), ao = g(o + 'ANK');
    if (k) J[s + 'K'] = ko ? V.toward(k, ko, 45) : k;
    if (a) J[s + 'A'] = ao ? V.toward(a, ao, 32) : a;
    const sh = g(s + 'SHO'); if (sh) J[s + 'S'] = V.add(sh, [0, 0, -45]);
    J[s + 'E'] = g(s + 'ELB'); J[s + 'W'] = g(s + 'WRA'); J[s + 'F'] = g(s + 'FIN');
    J[s + 'He'] = g(s + 'HEE'); J[s + 'T'] = g(s + 'TOE');
  }
  const c7 = g('C7'), clav = g('CLAV');
  if (c7 && clav) J.neck = V.add(V.mid(c7, clav), [0, 0, 10]);
  const hm = ['LFHD', 'RFHD', 'LBHD', 'RBHD'].map(g).filter(Boolean);
  if (hm.length >= 3) J.head = V.add(V.mul(hm.reduce(V.add), 1 / hm.length), [0, 0, -15]);
  const cap = (a, b, wa, wb, side) => { if (J[a] && J[b]) parts.push({kind: 'cap', a: J[a], b: J[b], wa, wb, side}); };
  for (const s of 'LR') {
    cap(s + 'H', s + 'K', 150, 104, s); cap(s + 'K', s + 'A', 100, 66, s); cap(s + 'He', s + 'T', 70, 52, s);
    if (J[s + 'A'] && J[s + 'He']) cap(s + 'A', s + 'He', 70, 64, s);
    cap(s + 'S', s + 'E', 96, 78, s); cap(s + 'E', s + 'W', 76, 56, s); cap(s + 'W', s + 'F', 56, 36, s);
  }
  if (J.LS && J.RS && J.LH && J.RH) parts.push({kind: 'torso', pts: [J.LS, J.RS, J.RH, J.LH], side: 'C'});
  if (J.neck && J.pelvis) cap('neck', 'pelvis', 230, 250, 'C');
  if (J.neck && J.head) cap('neck', 'head', 92, 92, 'C');
  if (J.head) parts.push({kind: 'head', c: J.head, r: 105, side: 'C'});
  return parts;
}
const BODY_COL = {C: [204, 210, 218], L: [172, 194, 228], R: [228, 188, 180]};
function drawBody(v, D, fr, alpha){
  const cx = v.cx, parts = bodyParts(D, fr);
  for (const p of parts) {
    if (p.kind === 'cap') { p.P = proj(v, p.a); p.Q = proj(v, p.b); p.depth = p.P && p.Q ? (p.P[2] + p.Q[2]) / 2 : -1e9; }
    else if (p.kind === 'torso') { p.Ps = p.pts.map(q => proj(v, q)); p.depth = p.Ps.every(Boolean) ? p.Ps.reduce((s, q) => s + q[2], 0) / 4 : -1e9; }
    else { p.P = proj(v, p.c); p.depth = p.P ? p.P[2] : -1e9; }
  }
  const ds = parts.map(p => p.depth).filter(d => d > -1e9), dmin = Math.min(...ds), dmax = Math.max(...ds);
  parts.sort((a, b) => b.depth - a.depth);
  const outline = 'rgba(10,12,15,0.9)';
  for (const p of parts) {
    if (p.depth === -1e9) continue;
    const shade = 0.62 + 0.38 * (dmax > dmin ? (dmax - p.depth) / (dmax - dmin) : 1);  // nearer parts are lighter
    const c = BODY_COL[p.side], fill = `rgba(${c.map(x => Math.round(x * shade)).join(',')},${alpha})`;
    cx.lineJoin = 'round';
    if (p.kind === 'cap') {
      const [x1, y1, , k1] = p.P, [x2, y2, , k2] = p.Q, ra = p.wa / 2 * k1, rb = p.wb / 2 * k2, ang = Math.atan2(y2 - y1, x2 - x1);
      cx.beginPath(); cx.arc(x1, y1, ra, ang + Math.PI / 2, ang + 1.5 * Math.PI); cx.arc(x2, y2, rb, ang - Math.PI / 2, ang + Math.PI / 2); cx.closePath();
    } else if (p.kind === 'torso') {
      cx.beginPath(); p.Ps.forEach((q, i) => i ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1])); cx.closePath();
      const k = p.Ps[0][3]; cx.lineWidth = 120 * k + 3; cx.strokeStyle = outline; cx.stroke(); cx.lineWidth = 120 * k; cx.strokeStyle = fill; cx.stroke(); cx.fillStyle = fill; cx.fill(); continue;
    } else {
      cx.beginPath(); cx.ellipse(p.P[0], p.P[1], p.r * p.P[3] * 0.86, p.r * p.P[3], 0, 0, 7);
    }
    cx.lineWidth = 1.5 * devicePixelRatio; cx.strokeStyle = outline; cx.stroke(); cx.fillStyle = fill; cx.fill();
  }
}
function drawShadow(v, D, c){
  if (!c) return; const q = proj(v, [c[0], c[1], D.floor]); if (!q) return;
  const g = v.cx.createRadialGradient(q[0], q[1], 0, q[0], q[1], 260 * q[3]);
  g.addColorStop(0, 'rgba(0,0,0,0.45)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  v.cx.save(); v.cx.translate(q[0], q[1]); v.cx.scale(1, 0.32); v.cx.translate(-q[0], -q[1]);
  v.cx.fillStyle = g; v.cx.beginPath(); v.cx.arc(q[0], q[1], 260 * q[3], 0, 7); v.cx.fill(); v.cx.restore();
}
function line(v, a, b){ const p = proj(v, a), q = proj(v, b); if (!p || !q) return; v.cx.beginPath(); v.cx.moveTo(p[0], p[1]); v.cx.lineTo(q[0], q[1]); v.cx.stroke(); }
function draw(v){
  const cv = v.cv, cx = v.cx, w = cv.clientWidth * devicePixelRatio, h = cv.clientHeight * devicePixelRatio;
  if (!w || !h) return;
  if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
  cx.clearRect(0, 0, w, h);
  const D = v.D, f = D ? frameOf(v) : 0;
  const c = D && D.com && D.com[f] && D.com[f][0] !== null ? D.com[f] : null, fz = D ? D.floor : -950;
  v.origin = document.getElementById('follow').checked && c ? [c[0], c[1], fz + 780] : [0, 0, fz + 780];
  cx.strokeStyle = '#1a2027'; cx.lineWidth = 1;
  const gx = Math.round(v.origin[0] / 500) * 500, gy = Math.round(v.origin[1] / 500) * 500;
  for (let g = -3000; g <= 3000; g += 500) line(v, [gx + g, gy - 1500, fz], [gx + g, gy + 1500, fz]);
  for (let g = -1500; g <= 1500; g += 500) line(v, [gx - 3000, gy + g, fz], [gx + 3000, gy + g, fz]);
  if (!D) return;
  const P = D.frames[f].map(p => proj(v, p)), lw = 2.6 * devicePixelRatio;
  if (D.com && document.getElementById('trail').checked) {
    cx.strokeStyle = 'rgba(230,180,80,0.55)'; cx.lineWidth = lw * 0.6; cx.beginPath(); let st = false;
    for (let i = 0; i <= f; i++) { const q = proj(v, D.com[i]); if (!q) continue; st ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1]); st = true; }
    cx.stroke();
  }
  const mode = MODE();
  drawShadow(v, D, c);
  if (mode !== 'skeleton') drawBody(v, D, D.frames[f], mode === 'both' ? 0.55 : 1);
  if (mode !== 'body') {
  const segs = D.segments.map(([a, b]) => [a, b, (P[a] && P[b]) ? (P[a][2] + P[b][2]) / 2 : 0]).sort((p, q) => q[2] - p[2]);
  cx.lineCap = 'round';
  for (const [a, b] of segs) { if (!P[a] || !P[b]) continue;
    const na = D.names[a], nb = D.names[b], side = na[0] === nb[0] ? na[0] : 'C';
    cx.strokeStyle = side === 'L' ? css('--l') : side === 'R' ? css('--r') : '#c8d0da'; cx.lineWidth = mode === 'both' ? lw * 0.7 : lw;
    cx.beginPath(); cx.moveTo(P[a][0], P[a][1]); cx.lineTo(P[b][0], P[b][1]); cx.stroke(); }
  }
  if (c) { const q = proj(v, c); if (q) { cx.fillStyle = '#e6b450'; cx.beginPath(); cx.arc(q[0], q[1], lw * 1.7, 0, 7); cx.fill(); } }
  const tabs = (D.first_frame - 1) / 100 + f / D.rate;
  v.ev.innerHTML = D.events.filter(e => Math.abs(e.time - tabs) < 0.06).map(e => `<span class="${e.context[0] === 'L' ? 'l' : 'r'}">${e.context} ${e.label}</span>`).join(' &middot; ');
  if (v.tab === 'curves') ['L', 'R'].forEach(side => {
    const ph = phaseOf(D, f, side);
    v.pane.querySelectorAll('svg').forEach(svg => { const ln = svg.querySelector('.cur' + side); if (!ln || !svg._X) return;
      if (ph === null) ln.setAttribute('opacity', 0); else { const x = svg._X(ph); ln.setAttribute('x1', x); ln.setAttribute('x2', x); ln.setAttribute('opacity', 0.9); } });
  });
}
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
addEventListener('keydown', e => { if (e.code === 'Space' && !['SELECT', 'INPUT'].includes(e.target.tagName) && document.getElementById('compare').classList.contains('on')) { e.preventDefault(); toggle(); } });
addEventListener('resize', () => views.forEach(draw));

document.addEventListener('click', e => { const d = document.querySelector('details.opts'); if (d.open && !d.contains(e.target)) d.open = false; });
// ---------- population
const axOpts = Object.entries(META.metrics).map(([k, d]) => `<option value="${k}">${d.label} (${d.unit})</option>`).join('');
const ax = document.getElementById('ax'), ay = document.getElementById('ay');
ax.innerHTML = axOpts; ay.innerHTML = axOpts; ax.value = 'speed'; ay.value = 'knee_swing_peak';
ax.onchange = ay.onchange = drawScatter;
function drawScatter(){
  const svg = document.getElementById('scatter'), W = 760, H = 520, pl = 58, pb = 46, pt = 14, pr = 14;
  const kx = ax.value, ky = ay.value, pts = INDEX.filter(s => s.m && s.m[kx] != null && s.m[ky] != null);
  if (!pts.length) { svg.innerHTML = ''; return; }
  const ext = k => { const v = pts.map(s => s.m[k]); let lo = Math.min(...v), hi = Math.max(...v); const p = (hi - lo) * 0.06 || 1; return [lo - p, hi + p]; };
  const [x0, x1] = ext(kx), [y0, y1] = ext(ky);
  const X = x => pl + (x - x0) / (x1 - x0) * (W - pl - pr), Y = y => pt + (y1 - y) / (y1 - y0) * (H - pt - pb);
  let g = '';
  const rx = REF.metrics[kx]; if (rx && kx !== 'stance_asym') g += `<rect x="${X(Math.max(rx.p5, x0))}" y="${pt}" width="${Math.max(0, X(Math.min(rx.p95, x1)) - X(Math.max(rx.p5, x0)))}" height="${H - pt - pb}" fill="#5aa9ff" opacity=".07"/>`;
  for (const t of niceTicks(x0, x1)) g += `<line x1="${X(t)}" x2="${X(t)}" y1="${pt}" y2="${H - pb}" stroke="#222c35"/><text x="${X(t)}" y="${H - pb + 14}" fill="#8a96a3" font-size="11" text-anchor="middle">${+t.toFixed(2)}</text>`;
  for (const t of niceTicks(y0, y1)) g += `<line x1="${pl}" x2="${W - pr}" y1="${Y(t)}" y2="${Y(t)}" stroke="#222c35"/><text x="${pl - 6}" y="${Y(t) + 4}" fill="#8a96a3" font-size="11" text-anchor="end">${+t.toFixed(2)}</text>`;
  const lx = META.metrics[kx], ly = META.metrics[ky];
  g += `<text x="${(pl + W - pr) / 2}" y="${H - 8}" fill="#c9d1da" font-size="12" text-anchor="middle">${lx.label} (${lx.unit})</text>`;
  g += `<text transform="translate(14 ${(pt + H - pb) / 2}) rotate(-90)" fill="#c9d1da" font-size="12" text-anchor="middle">${ly.label} (${ly.unit})</text>`;
  const sel = views.map(v => v.sub.value);
  for (const s of pts) {
    const on = sel.includes(s.subject);
    g += `<circle cx="${X(s.m[kx])}" cy="${Y(s.m[ky])}" r="${on ? 7 : 4.5}" fill="${s.group === 'stroke' ? '#ff7a6b' : '#5aa9ff'}" fill-opacity="${on ? 1 : 0.6}" stroke="${on ? '#fff' : 'none'}" stroke-width="1.5" data-s="${s.subject}" style="cursor:pointer"><title>${s.subject} (${s.group}) · ${lx.label}: ${fmt(s.m[kx], lx.nd)} · ${ly.label}: ${fmt(s.m[ky], ly.nd)}</title></circle>`;
  }
  svg.innerHTML = g;
  svg.querySelectorAll('circle').forEach(cn => cn.onclick = () => { views[+document.getElementById('target').value].select(cn.dataset.s); drawScatter(); popSide(); });
  popSide();
}
function stats(vals){ vals = vals.filter(v => v != null).sort((a, b) => a - b); if (!vals.length) return null;
  const m = vals.reduce((a, b) => a + b, 0) / vals.length, sd = Math.sqrt(vals.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(1, vals.length - 1));
  return {m, sd, n: vals.length, med: vals[Math.floor(vals.length / 2)]}; }
function popSide(){
  const kx = ax.value, ky = ay.value, d = META.metrics;
  const row = (k, grp) => { const s = stats(INDEX.filter(x => x.group === grp && x.m).map(x => x.m[k])); return s ? `${fmt(s.m, d[k].nd)} ± ${fmt(s.sd, d[k].nd)} (n=${s.n})` : '–'; };
  const corr = grp => { const p = INDEX.filter(s => s.group === grp && s.m && s.m[kx] != null && s.m[ky] != null);
    if (p.length < 5) return '–'; const a = p.map(s => s.m[kx]), b = p.map(s => s.m[ky]), ma = stats(a).m, mb = stats(b).m;
    let n = 0, da = 0, db = 0; a.forEach((x, i) => { n += (x - ma) * (b[i] - mb); da += (x - ma) ** 2; db += (b[i] - mb) ** 2; }); return (n / Math.sqrt(da * db)).toFixed(2); };
  const sel = views.map((v, i) => `<div class="statrow"><span>${i ? 'Right' : 'Left'} panel</span><b>${v.sub.value}</b></div>`).join('');
  document.getElementById('popSide').innerHTML = `
   <div class="card"><h3>${d[kx].label}</h3><div class="statrow"><span>Healthy</span><span>${row(kx, 'healthy')}</span></div><div class="statrow"><span>Stroke</span><span>${row(kx, 'stroke')}</span></div></div>
   <div class="card"><h3>${d[ky].label}</h3><div class="statrow"><span>Healthy</span><span>${row(ky, 'healthy')}</span></div><div class="statrow"><span>Stroke</span><span>${row(ky, 'stroke')}</span></div></div>
   <div class="card"><h3>How closely they move together</h3><div class="statrow"><span>Healthy (Pearson r)</span><b>${corr('healthy')}</b></div><div class="statrow"><span>Stroke (Pearson r)</span><b>${corr('stroke')}</b></div>
   <p style="color:var(--muted);font-size:12px;margin:8px 0 0">r near ±1 means a strong straight-line link; near 0 means none. Correlation doesn't show cause, and walking speed affects almost every gait measure.</p></div>
   <div class="card"><h3>Shown in Compare</h3>${sel}<p style="color:var(--muted);font-size:12px;margin:8px 0 0">Click any dot to load that person into the panel chosen above, then open Compare.</p></div>`;
}

// ---------- guide
document.getElementById('guideText').innerHTML = `
<h2>How people walk: healthy adults and stroke survivors</h2>
<p>This site shows lab recordings of <b>${COUNTS.healthy} healthy adults</b> (aged 21–86) and <b>${COUNTS.stroke} people recovering from a stroke</b> (recorded within five months of it),
each walking barefoot at their own comfortable speed over a 12 m walkway. In total it holds ${COUNTS.strides.toLocaleString()} strides. The recordings come from the open dataset of
Van Criekinge et al. (2023), made at the University of Antwerp's movement lab.</p>

<h3>What was measured</h3>
<ul><li><b>Movement:</b> 8 cameras tracked about 40 reflective markers on the skin at 100 frames per second. A standard body model (Vicon Plug-in Gait) turns them into joint angles.</li>
<li><b>Forces:</b> four plates in the floor measured how hard and in which direction each foot pushed. From these come joint moments and powers, but only for steps where one foot landed cleanly on a plate (${COUNTS.clean.toLocaleString()} strides).</li>
<li><b>Muscle activity:</b> sensors on the skin (surface EMG) recorded 14 muscles of the back and legs.</li></ul>

<h3>The gait cycle</h3>
<p>Every curve and percentage on this site is placed on the <b>gait cycle</b>, or stride: from one foot touching the ground to the same foot touching it again (0% to 100%).
In healthy walking that foot is on the ground (<b>stance</b>) for about 60% of the stride and in the air (<b>swing</b>) for about 40%.</p>
<div class="phase"><div style="flex:0 0 60%;background:#1f3d5a">stance ≈ 60%: weight acceptance → support → push-off</div><div style="flex:1;background:#2b3540">swing ≈ 40%: foot clears the floor</div></div>
<p style="color:var(--muted);font-size:12px">After a stroke the stance phase often gets longer, especially on the stronger leg, and the swing of the weaker leg changes.</p>

<h3>Using the Compare view</h3>
<ul><li>Choose a group, person and walking trial for each panel. The arrows step through people; "list by" sorts them by number, walking speed or number of findings.</li>
<li>In the 3D figure, <span class="l">blue is the left side</span>, <span class="r">red is the right side</span>, and the yellow dot is the body's centre of mass, with its path. Drag to rotate both views, scroll to zoom, and press space to play.</li>
<li><b>Align by stride</b> plays one stride of each person in the same screen time, so a very slow walker and a fast one can be compared moment by moment.</li>
<li>Under each figure there are three tabs: a plain-language <b>Reading</b>, <b>Metrics</b> compared with the healthy group, and <b>Curves</b>. The dashed cursor in the curves follows the 3D figure.</li></ul>

<h3>The measures</h3>
<dl>
<dt>Walking speed</dt><dd>Distance covered per second. It's the single most informative gait number: after stroke, below 0.4 m/s is usually linked to walking mainly at home, 0.4–0.8 m/s to limited walking outdoors, and above 0.8 m/s to independent walking in the community.</dd>
<dt>Cadence and stride length</dt><dd>Steps per minute and the distance of one stride. Speed = stride length × strides per second, so a slower walker may take shorter steps, fewer steps, or both.</dd>
<dt>Stance phase (% of stride) and asymmetry</dt><dd>How long each foot stays on the ground. A clear difference between legs (5 points or more) usually means the person trusts one leg less, and spends less time on the weaker one.</dd>
<dt>Stride time variability</dt><dd>How much stride duration changes from step to step (coefficient of variation). Healthy walking is very regular, at about 2–3%. Higher values point to less automatic, less stable walking.</dd>
<dt>Peak knee flexion in swing</dt><dd>How much the knee bends while the foot swings forward, normally about 55–65°. Too little ("stiff-knee gait") makes it hard to clear the floor. People then compensate by hitching the hip up or swinging the leg out to the side.</dd>
<dt>Hip, knee and ankle range of motion; peak hip extension</dt><dd>How far each joint moves through the stride. Hip extension at the end of stance (the leg trailing behind) is needed for a long step.</dd>
<dt>Pelvic obliquity range</dt><dd>How much the pelvis tilts side to side. A large value can mean hip hiking to lift a stiff leg.</dd>
<dt>Centre-of-mass vertical excursion</dt><dd>How far the body's centre rises and falls during a stride, normally a few centimetres.</dd>
<dt>Peak ankle push-off power</dt><dd>The power the calf muscles produce as the foot pushes off, the main source of forward propulsion. It's often much weaker on the affected side after stroke. It needs a clean force-plate strike.</dd>
<dt>Peak vertical ground force</dt><dd>The peak downward push of the foot, as % of body weight. Healthy walking shows two peaks a little above 100%. Slow walking flattens them.</dd>
<dt>Muscle activity curves</dt><dd>Tibialis anterior (front of the shin) lifts the foot: active at heel strike and in swing. Gastrocnemius (calf) pushes off: active in late stance. Each person's curves are scaled to their own maximum, so compare timing and shape, not height, between people.</dd>
</dl>

<h3>How the readings are made</h3>
<p>Each value is compared with the ${COUNTS.healthy} healthy adults. A finding is marked <span style="color:var(--flag)">red</span> when a value is more than 2 standard deviations from the healthy mean (or, for speed, below 0.8 m/s),
and <span style="color:var(--note)">yellow</span> for differences worth noting. The text names typical explanations from gait research. They are possibilities, not diagnoses.</p>

<h3>Limits to keep in mind</h3>
<ul><li>Everyone walked at their own speed, and speed itself changes almost every measure. A slow healthy walker and a stroke survivor at the same speed are the fairest comparison: use the Population view to find them.</li>
<li>The healthy reference covers ages 21–86 together. Ages, sex and which side the stroke affected are in the paper's supplementary tables, not in the files used here.</li>
<li>Force-based measures exist only for steps with a clean force-plate strike. That's about 2.5 per leg for healthy adults and 1 for stroke survivors, and 17 stroke survivors have none.</li>
<li>Three stroke survivors held a physiotherapist's hand while walking. Their panels say so.</li>
<li>This is a research dataset viewed for education and exploration. Nothing here is a medical assessment.</li></ul>

<h3>Methods in brief</h3>
<p>Raw C3D files were read directly. Gaps of up to 20 frames were filled, then joint angles, forces and markers were low-pass filtered at 10 Hz (zero lag).
Muscle signals were band-passed at 10–300 Hz, rectified and smoothed over 50 ms. Strides were cut at the recorded foot-strike events and resampled to 101 points.
Force data was kept only when the stance foot alone stood on the plates it loaded. The code is in the project repository (gaitkit).</p>

<h3>Credit</h3>
<p>Van Criekinge T, Saeys W, Truijen S, Vereeck L, Sloot LH, Hallemans A. A full-body motion capture gait dataset of 138 able-bodied adults across the life span and 50 stroke survivors.
<i>Scientific Data</i> 10, 852 (2023). <a href="https://doi.org/10.1038/s41597-023-02767-y" target="_blank" rel="noopener">doi:10.1038/s41597-023-02767-y</a> ·
Data: <a href="https://doi.org/10.6084/m9.figshare.c.6503791.v1" target="_blank" rel="noopener">Figshare collection</a>.</p>`;

// ---------- start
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
