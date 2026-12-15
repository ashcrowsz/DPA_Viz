"""3D stick-figure viewer for a C3D walking trial, as a self-contained HTML file.

Usage:  python -m gaitkit.viz3d TRIAL.c3d [OUT.html]
Drag to rotate, scroll to zoom, space to play/pause, arrow keys to step.
Also offers `snapshot(path, frames, out_png)` for static matplotlib figures.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .c3dio import read_c3d

SEGMENTS = [
    # head and trunk
    ("LFHD", "RFHD"), ("RFHD", "RBHD"), ("RBHD", "LBHD"), ("LBHD", "LFHD"),
    ("C7", "T10"), ("CLAV", "STRN"), ("C7", "CLAV"), ("LSHO", "RSHO"),
    ("LSHO", "C7"), ("RSHO", "C7"),
    # arms
    ("LSHO", "LELB"), ("LELB", "LWRA"), ("LWRA", "LFIN"),
    ("RSHO", "RELB"), ("RELB", "RWRA"), ("RWRA", "RFIN"),
    # pelvis
    ("LASI", "RASI"), ("RASI", "RPSI"), ("RPSI", "LPSI"), ("LPSI", "LASI"),
    # legs
    ("LASI", "LTHI"), ("LTHI", "LKNE"), ("LKNE", "LTIB"), ("LTIB", "LANK"),
    ("LANK", "LHEE"), ("LHEE", "LTOE"), ("LANK", "LTOE"),
    ("RASI", "RTHI"), ("RTHI", "RKNE"), ("RKNE", "RTIB"), ("RTIB", "RANK"),
    ("RANK", "RHEE"), ("RHEE", "RTOE"), ("RANK", "RTOE"),
]


def trial_payload(path, step: int = 1) -> dict:
    c = read_c3d(path)
    names = sorted({m for s in SEGMENTS for m in s if m in c.point_labels})
    xyz = np.stack([c.marker(m) for m in names], axis=1)[::step]  # (F, M, 3)
    com = c.marker("CentreOfMass")[::step] if "CentreOfMass" in c.point_labels else None
    centre = np.nanmean(xyz.reshape(-1, 3), axis=0)
    xyz = np.round(xyz - centre, 1)
    data = {
        "title": f"{Path(path).parent.name} / {Path(path).name}",
        "rate": c.point_rate / step,
        "names": names,
        "segments": [[names.index(a), names.index(b)] for a, b in SEGMENTS if a in names and b in names],
        "frames": np.where(np.isnan(xyz), None, xyz).tolist(),
        "events": [e for e in c.events() if e["label"] in ("Foot Strike", "Foot Off")],
        "first_frame": c.first_frame,
    }
    if com is not None:
        data["com"] = np.where(np.isnan(com - centre), None, np.round(com - centre, 1)).tolist()
    return data


HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>__TITLE__</title>
<style>
 html,body{margin:0;height:100%;background:#101418;color:#dde3ea;font:13px system-ui,sans-serif}
 #bar{position:fixed;left:0;right:0;bottom:0;display:flex;gap:10px;align-items:center;padding:8px 14px;background:#0008}
 #bar input[type=range]{flex:1} button{background:#2a3440;color:#dde3ea;border:1px solid #445;border-radius:4px;padding:4px 10px;cursor:pointer}
 #info{position:fixed;top:10px;left:14px;line-height:1.5} .l{color:#5aa9ff}.r{color:#ff7a6b}
</style></head><body>
<canvas id="c"></canvas>
<div id="info"><b>__TITLE__</b><br><span class="l">left</span> / <span class="r">right</span> &middot; drag to rotate, scroll to zoom, space plays<br><span id="ev"></span></div>
<div id="bar"><button id="play">Play</button><input id="t" type="range" min="0" value="0"><span id="time"></span>
<label><input id="trail" type="checkbox" checked> CoM trail</label>
<select id="speed"><option value="0.25">0.25x</option><option value="0.5">0.5x</option><option value="1" selected>1x</option></select></div>
<script>
const D = __DATA__;
const cv = document.getElementById('c'), cx = cv.getContext('2d');
const slider = document.getElementById('t'); slider.max = D.frames.length - 1;
let yaw = -0.6, pitch = 0.25, zoom = 1, f = 0, playing = false, last = 0;
function resize(){cv.width = innerWidth*devicePixelRatio; cv.height = innerHeight*devicePixelRatio; cv.style.width=innerWidth+'px'; cv.style.height=innerHeight+'px'; draw();}
addEventListener('resize', resize);
function proj(p){ // lab frame: z up. rotate about z (yaw) then tilt (pitch)
  if(!p || p[0]===null) return null;
  const cy=Math.cos(yaw), sy=Math.sin(yaw), cp=Math.cos(pitch), sp=Math.sin(pitch);
  const x = p[0]*cy - p[1]*sy, y = p[0]*sy + p[1]*cy, z = p[2];
  const yy = y*cp + z*sp, zz = -y*sp + z*cp;
  const s = zoom * Math.min(cv.width, cv.height) / 2600, d = 6000/(6000 + yy);
  return [cv.width/2 + x*s*d, cv.height*0.55 - zz*s*d, yy];
}
function side(name){return name[0]==='L'?'#5aa9ff':name[0]==='R'?'#ff7a6b':'#c8d0da';}
function floor(){
  cx.strokeStyle='#26303a'; cx.lineWidth=1;
  const z = -1000; // approx floor relative to centred data
  for(let g=-6000; g<=6000; g+=500){
    let a=proj([g,-1500,z]), b=proj([g,1500,z]); if(a&&b){cx.beginPath();cx.moveTo(a[0],a[1]);cx.lineTo(b[0],b[1]);cx.stroke();}
  }
  for(let g=-1500; g<=1500; g+=500){
    let a=proj([-6000,g,z]), b=proj([6000,g,z]); if(a&&b){cx.beginPath();cx.moveTo(a[0],a[1]);cx.lineTo(b[0],b[1]);cx.stroke();}
  }
}
function draw(){
  cx.clearRect(0,0,cv.width,cv.height); floor();
  const P = D.frames[f].map(proj), lw = 3*devicePixelRatio;
  if(D.com && document.getElementById('trail').checked){
    cx.strokeStyle='#e5c07b88'; cx.lineWidth=lw*0.6; cx.beginPath(); let started=false;
    for(let i=0;i<=f;i++){const q=proj(D.com[i]); if(!q) continue; started?cx.lineTo(q[0],q[1]):cx.moveTo(q[0],q[1]); started=true;}
    cx.stroke();
  }
  const segs = D.segments.map(([a,b])=>[a,b,(P[a]&&P[b])?(P[a][2]+P[b][2])/2:0]).sort((u,v)=>v[2]-u[2]);
  for(const [a,b] of segs){ if(!P[a]||!P[b]) continue;
    cx.strokeStyle = side(D.names[a]===D.names[b]?D.names[a]:(D.names[a][0]===D.names[b][0]?D.names[a]:'C'));
    cx.lineWidth = lw; cx.lineCap='round'; cx.beginPath(); cx.moveTo(P[a][0],P[a][1]); cx.lineTo(P[b][0],P[b][1]); cx.stroke(); }
  for(let i=0;i<P.length;i++){ if(!P[i]) continue; cx.fillStyle=side(D.names[i]); cx.beginPath(); cx.arc(P[i][0],P[i][1],lw*0.9,0,7); cx.fill(); }
  if(D.com){const q=proj(D.com[f]); if(q){cx.fillStyle='#e5c07b'; cx.beginPath(); cx.arc(q[0],q[1],lw*1.6,0,7); cx.fill();}}
  const t = f / D.rate; slider.value = f;
  document.getElementById('time').textContent = t.toFixed(2)+' s';
  const tabs = (D.first_frame-1)/D.rate + t;
  const near = D.events.filter(e=>Math.abs(e.time - tabs) < 0.06).map(e=>`<span class="${e.context[0]==='L'?'l':'r'}">${e.context} ${e.label}</span>`);
  document.getElementById('ev').innerHTML = near.join(' &middot; ');
}
function tick(ts){ if(!playing) return; const sp=+document.getElementById('speed').value;
  if(ts-last >= 1000/(D.rate*sp)){ f=(f+1)%D.frames.length; last=ts; draw(); } requestAnimationFrame(tick); }
function toggle(){ playing=!playing; document.getElementById('play').textContent=playing?'Pause':'Play'; if(playing) requestAnimationFrame(tick); }
document.getElementById('play').onclick=toggle;
slider.oninput=()=>{f=+slider.value; draw();};
document.getElementById('trail').onchange=draw;
let drag=null; cv.onpointerdown=e=>drag=[e.clientX,e.clientY,yaw,pitch];
onpointerup=()=>drag=null;
onpointermove=e=>{ if(!drag) return; yaw=drag[2]+(e.clientX-drag[0])*0.01; pitch=Math.max(-1.4,Math.min(1.4,drag[3]+(e.clientY-drag[1])*0.01)); draw(); };
cv.onwheel=e=>{ e.preventDefault(); zoom*=Math.exp(-e.deltaY*0.001); draw(); };
onkeydown=e=>{ if(e.code==='Space'){e.preventDefault(); toggle();} if(e.code==='ArrowRight'){f=Math.min(f+1,D.frames.length-1);draw();} if(e.code==='ArrowLeft'){f=Math.max(f-1,0);draw();} };
resize();
</script></body></html>"""


def to_html(path, out=None, step: int = 1) -> Path:
    data = trial_payload(path, step)
    out = Path(out) if out else Path("viz") / (Path(path).parent.name + "_" + Path(path).stem.replace(" ", "") + ".html")
    out.parent.mkdir(parents=True, exist_ok=True)
    html = HTML.replace("__TITLE__", data["title"]).replace("__DATA__", json.dumps(data, separators=(",", ":")))
    out.write_text(html, encoding="utf-8")
    return out


def snapshot(path, frames, out_png, elev=15, azim=-60):
    """Static matplotlib 3D figure: stick figures at the given frame indices, side by side."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    data = trial_payload(path)
    X = np.array(data["frames"], dtype=float)
    fig = plt.figure(figsize=(4 * len(frames), 5))
    for n, fr in enumerate(frames):
        ax = fig.add_subplot(1, len(frames), n + 1, projection="3d")
        P = X[fr]
        for a, b in data["segments"]:
            col = "#2a6fdb" if data["names"][a][0] == "L" else "#d62728" if data["names"][a][0] == "R" else "#555"
            ax.plot(*P[[a, b]].T, color=col, lw=2)
        mid = np.nanmean(P, axis=0)
        r = 1000
        ax.set(xlim=(mid[0] - r, mid[0] + r), ylim=(mid[1] - r, mid[1] + r), zlim=(mid[2] - r, mid[2] + r),
               title=f"t = {fr / data['rate']:.2f} s")
        ax.set_box_aspect((1, 1, 1))
        ax.view_init(elev=elev, azim=azim)
        ax.set_xticklabels([]); ax.set_yticklabels([]); ax.set_zticklabels([])
    fig.suptitle(data["title"])
    fig.tight_layout()
    fig.savefig(out_png, dpi=110)
    plt.close(fig)
    return out_png


if __name__ == "__main__":
    a = sys.argv[1:]
    print(to_html(a[0], a[1] if len(a) > 1 else None))
