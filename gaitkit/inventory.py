"""Build a per-trial and per-subject inventory of the C3D dataset.

Usage:  python -m gaitkit.inventory [DATA_ROOT] [OUT_DIR]
Writes trials.csv, subjects.csv and inventory_report.md to OUT_DIR (default: ./inventory).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .c3dio import read_c3d

MUSCLES = ["RERS", "LERS", "RRF", "LRF", "RVL", "LVL", "RBF", "LBF",
           "RST", "LST", "RTA", "LTA", "RGAS", "LGAS"]
ALIASES = {"RTIA": "RTA", "LTIA": "LTA", "RBF1": "RBF", "RBF2": "RBF", "LBF1": "LBF", "LBF2": "LBF"}
# Names recovered by gaitkit.emglabels; only the validated "same_subject" tier is used.
LABEL_MAP_FILE = Path("inventory") / "emg_label_map.csv"
ACCEPTED_SOURCES = {"same_subject"}
_label_map = None


def recovered_labels() -> dict:
    global _label_map
    if _label_map is None:
        _label_map = {}
        if LABEL_MAP_FILE.exists():
            m = pd.read_csv(LABEL_MAP_FILE)
            m = m[m.source.isin(ACCEPTED_SOURCES) & m.looks_like_emg]
            for r in m.itertuples():
                _label_map[(r.subject, r.file, int(r.channel_index))] = r.muscle
    return _label_map
KEY_MARKERS = ["LASI", "RASI", "LPSI", "RPSI", "LHEE", "RHEE", "LTOE", "RTOE",
               "LANK", "RANK", "LKNE", "RKNE", "C7", "T10"]
MODEL_OUTPUTS = ["LHipAngles", "RHipAngles", "LKneeAngles", "RKneeAngles",
                 "LAnkleAngles", "RAnkleAngles", "LHipMoment", "RHipMoment",
                 "LKneeMoment", "RKneeMoment", "LAnkleMoment", "RAnkleMoment",
                 "LHipPower", "RHipPower", "CentreOfMass"]
EMG_STD_MIN = 0.005   # V; below this a channel is treated as flat/absent
EMG_NOISE_MAX = 0.8   # V; unconnected sensors read ~1.1 V std of noise
HF_MIN = 0.5          # share of power above 20 Hz; below this it is artefact, not EMG
FZ_MIN = 100.0        # N; a plate counts as "loaded" above this |Fz|


def _hf_fraction(x: np.ndarray, fs: float, cut: float = 20.0) -> float:
    x = x - x.mean()
    p = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / fs)
    tot = p[f > 0].sum()
    return float(p[f > cut].sum() / tot) if tot > 0 else 0.0


def _clean(label: str) -> str:
    lab = label.split(".", 1)[-1].strip()
    return ALIASES.get(lab, lab)


def is_static(group: str, fname: str) -> bool:
    stem = Path(fname).stem.lower()
    # Stroke statics are named "... Cal NN"; TVC47 uses the healthy-style "BWA (0)".
    return stem.endswith("(0)") or (group == "stroke" and "cal" in stem)


def subject_id(group: str, folder: str) -> str:
    m = re.search(r"(\d+)", folder)
    n = int(m.group(1)) if m else -1
    return f"SUBJ{n:03d}" if group == "healthy" else f"TVC{n:02d}"


def inspect_trial(path: Path, group: str, subj: str) -> dict:
    row = {"group": group, "subject": subj, "file": path.name,
           "static": is_static(group, path.name), "size_mb": path.stat().st_size / 1e6}
    try:
        c = read_c3d(path)
    except Exception as e:  # noqa: BLE001
        row["error"] = f"{type(e).__name__}: {e}"
        return row
    labels = set(c.point_labels)
    row.update(point_rate=c.point_rate, analog_rate=c.analog_rate, frames=c.n_frames,
               duration_s=round(c.n_frames / c.point_rate, 2) if c.point_rate else np.nan,
               n_points=len(c.point_labels), n_analog=len(c.analog_labels))
    # marker gaps
    gaps = {}
    for m in KEY_MARKERS:
        if m in labels:
            gaps[m] = float(np.isnan(c.marker(m)[:, 0]).mean())
        else:
            gaps[m] = 1.0
    row["missing_key_markers"] = ",".join(m for m, g in gaps.items() if g == 1.0)
    row["worst_marker_gap_pct"] = round(100 * max(v for v in gaps.values() if v < 1.0) if any(v < 1.0 for v in gaps.values()) else 100, 1)
    row["has_model_outputs"] = sum(o in labels for o in MODEL_OUTPUTS)
    row["has_kinetics"] = all(o in labels for o in ["LHipMoment", "RHipMoment"])
    # analog: EMG + force plates
    emg_ok, emg_present = [], []
    plates_loaded = 0
    if c.analog is not None:
        clean = [_clean(l) for l in c.analog_labels]
        rec = recovered_labels()
        n_rec = 0
        for k in range(len(clean)):
            if (subj, path.name, k) in rec:
                clean[k] = rec[(subj, path.name, k)]
                n_rec += 1
        row["emg_labels_recovered"] = n_rec
        std = c.analog.std(0)
        for mus in MUSCLES:
            if mus in clean:
                emg_present.append(mus)
                if EMG_STD_MIN < std[clean.index(mus)] < EMG_NOISE_MAX:
                    emg_ok.append(mus)
        # Active labelled channels dominated by <20 Hz power: real EMG with heavy
        # movement artefact; usable after 10-300 Hz band-pass but worth checking.
        row["emg_artefact_heavy"] = ",".join(
            m for m in emg_ok if _hf_fraction(c.analog[:, clean.index(m)], c.analog_rate) < HF_MIN)
        # Channels named only by number (e.g. "7") but carrying an EMG-like signal.
        row["emg_unlabelled_active"] = sum(
            l.isdigit() and EMG_STD_MIN < s < EMG_NOISE_MAX
            and _hf_fraction(c.analog[:, k], c.analog_rate) >= HF_MIN
            for k, (l, s) in enumerate(zip(clean, std)))
        for k in range(1, 5):
            for cand in (f"Fz{k}",):
                if cand in clean:
                    fz = c.analog[:, clean.index(cand)]
                    if np.nanmax(np.abs(fz)) > FZ_MIN:
                        plates_loaded += 1
    row["emg_channels_labelled"] = len(emg_present)
    row["emg_channels_active"] = len(emg_ok)
    row["emg_missing"] = ",".join(m for m in MUSCLES if m not in emg_ok)
    row["plates_loaded"] = plates_loaded
    # events
    ev = c.events()
    for side in ("Left", "Right"):
        for lab, short in (("Foot Strike", "FS"), ("Foot Off", "FO")):
            row[f"{side[0]}_{short}"] = sum(e["context"] == side and e["label"] == lab for e in ev)
    row["error"] = ""
    return row


def build(root: Path) -> pd.DataFrame:
    groups = {"healthy": root / "138_HealthyPiG_10.05", "stroke": root / "50_StrokePiG"}
    rows = []
    for group, gdir in groups.items():
        for sdir in sorted(p for p in gdir.iterdir() if p.is_dir()):
            subj = subject_id(group, sdir.name)
            files = sorted(sdir.glob("*.c3d"))
            if not files:
                rows.append({"group": group, "subject": subj, "file": "", "error": "no c3d files"})
            for f in files:
                rows.append(inspect_trial(f, group, subj))
        print(f"{group}: done")
    return pd.DataFrame(rows)


def summarise(trials: pd.DataFrame) -> pd.DataFrame:
    dyn = trials[~trials["static"].fillna(False).astype(bool)]
    g = dyn.groupby(["group", "subject"])
    subj = pd.DataFrame({
        "n_static": trials.groupby(["group", "subject"])["static"].sum(),
        "n_walking": g.size(),
        "n_read_errors": g["error"].apply(lambda s: (s.fillna("") != "").sum()),
        "kinematics_all_trials": g["has_model_outputs"].min() >= 6,
        "kinetics_any_trial": g["has_kinetics"].any(),
        "plates_loaded_total": g["plates_loaded"].sum(),
        "emg_active_max": g["emg_channels_active"].max(),
        "emg_unlabelled_active_max": g["emg_unlabelled_active"].max(),
        "emg_artefact_heavy": g["emg_artefact_heavy"].apply(
            lambda s: ",".join(sorted({m for v in s.fillna("") for m in v.split(",") if m}))),
        "left_strikes": g["L_FS"].sum(),
        "right_strikes": g["R_FS"].sum(),
        "worst_marker_gap_pct": g["worst_marker_gap_pct"].max(),
    }).reset_index()
    subj["has_emg"] = subj["emg_active_max"] >= 10
    return subj


PAPER_NO_EMG = {f"SUBJ{n:03d}" for n in [23, 48, 54, 72, 85, *range(118, 139)]} | {"TVC11", "TVC55", "TVC57"}


def report(trials: pd.DataFrame, subj: pd.DataFrame) -> str:
    out = ["# Dataset inventory", ""]
    for grp in ("healthy", "stroke"):
        s = subj[subj.group == grp]
        t = trials[trials.group == grp]
        out += [f"## {grp.title()} ({len(s)} subjects, {len(t)} C3D files)", "",
                f"- Walking trials per subject: min {s.n_walking.min()}, median {s.n_walking.median():.0f}, max {s.n_walking.max()}",
                f"- Subjects without a static trial: {', '.join(s[s.n_static == 0].subject) or 'none'}",
                f"- Subjects with fewer than 3 walking trials: {', '.join(s[s.n_walking < 3].subject) or 'none'}",
                f"- Files that failed to read: {int((t.error.fillna('') != '').sum())}",
                f"- Subjects with active EMG (>=10 of 14 muscles): {int(s.has_emg.sum())} / {len(s)}",
                f"- Subjects with PiG kinetics in any trial: {int(s.kinetics_any_trial.sum())} / {len(s)}",
                f"- Subjects with a loaded force plate in any trial: {int((s.plates_loaded_total > 0).sum())} / {len(s)}",
                ""]
    no_emg = set(subj[~subj.has_emg].subject)
    out += ["## Cross-check against the paper", "",
            f"- Paper lists {len(PAPER_NO_EMG)} subjects without EMG; inventory finds {len(no_emg)}.",
            f"- Without EMG here but not listed in the paper: {', '.join(sorted(no_emg - PAPER_NO_EMG)) or 'none'}",
            f"- Listed in the paper but EMG found here: {', '.join(sorted(PAPER_NO_EMG - no_emg)) or 'none'}",
            "", "### Subjects with partial or unlabelled EMG", "",
            "| subject | labelled muscles active (max) | unlabelled channels with signal (max) |",
            "|---|---|---|"]
    part = subj[(subj.emg_active_max.between(1, 13)) | (subj.emg_unlabelled_active_max > 0)]
    out += [f"| {r.subject} | {r.emg_active_max} | {r.emg_unlabelled_active_max} |" for r in part.itertuples()]
    out += [""]
    errs = trials[trials.error.fillna("") != ""]
    if len(errs):
        out += ["## Read errors", ""] + [f"- {r.subject} `{r.file}`: {r.error}" for r in errs.itertuples()] + [""]
    return "\n".join(out)


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path(argv[0]) if argv else Path(".")
    outdir = Path(argv[1]) if len(argv) > 1 else root / "inventory"
    outdir.mkdir(parents=True, exist_ok=True)
    trials = build(root)
    subj = summarise(trials)
    trials.to_csv(outdir / "trials.csv", index=False)
    subj.to_csv(outdir / "subjects.csv", index=False)
    (outdir / "inventory_report.md").write_text(report(trials, subj), encoding="utf-8")
    print(f"Wrote {outdir}")


if __name__ == "__main__":
    main()
