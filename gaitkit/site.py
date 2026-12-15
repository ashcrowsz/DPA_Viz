"""Data export for the Astryx web app in web/.

Usage:  python -m gaitkit.site [DATA_ROOT] [OUT_DIR=web/public] [--step 2] [--reuse viz/explorer/data]
Writes OUT_DIR/data/index.json (subject list, healthy reference, metric and curve definitions, counts),
OUT_DIR/data/trials/<trial>.json (3D frames, one per walking trial) and
OUT_DIR/data/subjects/<subject>.json (metrics, readings and mean curves).
Trial files that already exist are kept. --reuse converts trial files from the old static explorer
(window.TRIALS[...] = {...}; scripts) instead of re-reading the C3D files.
Needs inventory/ (gaitkit.inventory, gaitkit.subjects) and processed/ (gaitkit.pipeline).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .explorer import GROUP_DIRS, METRICS, CURVES, _compact, _num, subject_info
from .inventory import is_static, subject_id
from .summaries import build_payloads
from .viz3d import trial_payload


def _dump(obj, path: Path):
    path.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def build(root: Path, out: Path, step: int = 2, reuse: Path | None = None) -> Path:
    tdir, sdir_out = out / "data" / "trials", out / "data" / "subjects"
    tdir.mkdir(parents=True, exist_ok=True)
    sdir_out.mkdir(parents=True, exist_ok=True)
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
                target = tdir / f"{key}.json"
                if not target.exists():
                    old = reuse / f"{key}.js" if reuse else None
                    if old is not None and old.exists():
                        txt = old.read_text(encoding="utf-8")
                        target.write_text(txt[txt.index("]=", txt.index("window.TRIALS[")) + 2:].rstrip().rstrip(";"),
                                          encoding="utf-8")
                    else:
                        try:
                            p = _compact(trial_payload(f, step=step))
                        except Exception as e:  # noqa: BLE001
                            print("skip", f, e)
                            continue
                        if not p["frames"]:
                            continue
                        _dump(p, target)
                trials.append({"key": key, "name": f.name})
            if not trials:
                continue
            entry = {"subject": subj, "group": group, "trials": trials, **info.get(subj, {})}
            ps = per_subject.get(subj)
            if ps:
                m = ps["metrics"]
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
                entry["assisted"] = bool(m.get("assisted"))
                _dump({**ps, "info": info.get(subj, {})}, sdir_out / f"{subj}.json")
            index.append(entry)
        print(f"{group}: done")
    index.sort(key=lambda s: (s["group"], int("".join(ch for ch in s["subject"] if ch.isdigit()))))
    meta = {"metrics": {k: {"label": v[0], "unit": v[1], "nd": v[2], "sided": v[3]} for k, v in METRICS.items()},
            "curves": [{"key": c[0], "label": c[2], "unit": c[3], "kinetic": c[4]} for c in CURVES]}
    meta["metrics"]["stance_asym"] = {"label": "Stance asymmetry (|L - R|)", "unit": "% of stride", "nd": 1, "sided": False}
    counts = {"healthy": int((df.group == "healthy").sum()), "stroke": int((df.group == "stroke").sum()),
              "strides": int(df.n_strides.sum()), "clean": int(df.n_clean.sum())}
    _dump({"index": index, "ref": ref, "meta": meta, "counts": counts}, out / "data" / "index.json")
    return out / "data" / "index.json"


def main(argv=None):
    argv = argv or sys.argv[1:]
    opt = lambda name: argv[argv.index(name) + 1] if name in argv else None  # noqa: E731
    vals = {argv[i + 1] for i, a in enumerate(argv) if a in ("--step", "--reuse") and i + 1 < len(argv)}
    pos = [a for a in argv if not a.startswith("--") and a not in vals]
    root = Path(pos[0]) if pos else Path(".")
    out = Path(pos[1]) if len(pos) > 1 else root / "web" / "public"
    reuse = Path(opt("--reuse")) if opt("--reuse") else None
    print(build(root, out, int(opt("--step") or 2), reuse))


if __name__ == "__main__":
    main()
