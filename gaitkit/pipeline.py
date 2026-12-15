"""Stride-level processing, following Van Criekinge et al. (2023), Methods.

Usage:  python -m gaitkit.pipeline [DATA_ROOT] [OUT_DIR] [--points N]
Writes OUT_DIR/strides.csv (one row per stride) and OUT_DIR/<group>_strides.npz
(time-normalised curves, one array per variable: (n_strides, N, k)).

Per walking trial:
  1. Kinematics, kinetics, markers and centre of mass: gaps of up to 20 frames are
     interpolated, then a 2nd-order Butterworth low-pass at 10 Hz is run forwards and
     backwards (zero lag, effective 4th order). Longer gaps stay NaN.
  2. EMG: band-pass 10-300 Hz (2nd order, forwards and backwards), rectified, then a
     50 ms moving average gives the linear envelope.
  3. Strides run from one foot strike to the next foot strike of the same side, using
     the events stored in the C3D (set in Vicon Nexus and checked visually by the
     authors). A stride needs exactly one foot off of that side in between.
  4. Each stride is resampled to N points (default 101; the paper used 1000).
     Variables are stored for the stride's own side (e.g. a right stride stores
     RKneeAngles as "KneeAngles" and RTA as "TA").
  5. Kinetics are kept only for strides whose stance phase is a clean strike: the
     stance foot is on one or two loaded force plates (cross-plate strikes allowed)
     from foot strike to foot off, and the other foot never touches a loaded plate
     in that time. Other strides have NaN kinetics.
  6. EMG envelopes are normalised per subject and muscle to the maximum over all
     of that subject's strides (as in the paper).
  7. The walking direction comes from the heel; centre-of-mass curves are expressed
     relative to the stride start and rotated so +x is the walking direction.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, filtfilt

from .c3dio import read_c3d
from .inventory import (EMG_NOISE_MAX, EMG_STD_MIN, _clean, is_static, recovered_labels,
                        subject_id)

GROUP_DIRS = {"healthy": "138_HealthyPiG_10.05", "stroke": "50_StrokePiG"}
ASSISTED = {"TVC48", "TVC51", "TVC54"}  # held the physiotherapist's hand (paper)

KINEMATICS = ["HipAngles", "KneeAngles", "AnkleAngles", "PelvisAngles", "FootProgressAngles",
              "ThoraxAngles", "SpineAngles"]
KINETICS = ["HipMoment", "KneeMoment", "AnkleMoment", "HipPower", "KneePower", "AnklePower",
            "NormalisedGRF"]
MUSCLES = ["ERS", "RF", "VL", "BF", "ST", "TA", "GAS"]
FOOT = ["HEE", "TOE", "ANK"]
MAX_GAP = 20          # frames; longer gaps are not filled (paper: max 20 frames)
LOAD_N = 20.0         # N; a plate is "loaded" above this vertical force
STRIDE_S = (0.6, 4.0)  # plausible stride duration in seconds
POINT_RATE = 100.0     # Hz, marker rate of this dataset
CONTACT_SPEED = 500.0  # mm/s; a foot marker slower than this can be in floor contact


def lowpass(x: np.ndarray, fs: float, fc: float = 10.0) -> np.ndarray:
    """Fill gaps <= MAX_GAP by linear interpolation, filter, then restore longer gaps."""
    x = np.asarray(x, float)
    out = np.full_like(x, np.nan)
    b, a = butter(2, fc / (fs / 2))
    for j in range(x.shape[1]):
        v = x[:, j]
        ok = np.isfinite(v)
        if ok.sum() < 20:
            continue
        idx = np.arange(len(v))
        filled = np.interp(idx, idx[ok], v[ok])
        # mark gaps longer than MAX_GAP (and leading/trailing gaps) to restore later
        bad = ~ok
        long_gap = np.zeros_like(bad)
        start = None
        for i, g in enumerate(np.append(bad, False)):
            if g and start is None:
                start = i
            elif not g and start is not None:
                if i - start > MAX_GAP or start == 0 or i == len(v):
                    long_gap[start:i] = True
                start = None
        # filter each contiguous usable run separately
        run_ok = ~long_gap
        edges = np.flatnonzero(np.diff(np.r_[0, run_ok.astype(int), 0]))
        for s, e in zip(edges[::2], edges[1::2]):
            if e - s > 3 * max(len(a), len(b)) * 3:
                out[s:e, j] = filtfilt(b, a, filled[s:e])
            else:
                out[s:e, j] = filled[s:e]
    return out


def emg_envelope(x: np.ndarray, fs: float) -> np.ndarray:
    b, a = butter(2, [10 / (fs / 2), 300 / (fs / 2)], btype="band")
    y = np.abs(filtfilt(b, a, x - np.mean(x)))
    n = int(0.05 * fs)
    return np.convolve(y, np.ones(n) / n, mode="same")


def resample(seg: np.ndarray, n: int) -> np.ndarray:
    """(T, k) -> (n, k) by linear interpolation over normalised time. NaN if >5% missing."""
    T = len(seg)
    t0, t1 = np.linspace(0, 1, T), np.linspace(0, 1, n)
    out = np.full((n, seg.shape[1]), np.nan)
    for j in range(seg.shape[1]):
        v = seg[:, j]
        ok = np.isfinite(v)
        if ok.mean() >= 0.95 and ok[0] and ok[-1]:
            out[:, j] = np.interp(t1, t0[ok], v[ok])
    return out


def _inside(xy: np.ndarray, corners: np.ndarray, margin: float = 0.0) -> np.ndarray:
    lo = corners[:, :2].min(0) - margin
    hi = corners[:, :2].max(0) + margin
    return np.all((xy >= lo) & (xy <= hi), axis=-1)


def plate_forces(c) -> tuple[np.ndarray, np.ndarray]:
    """Vertical force per plate at point rate (frames, plates) and plate corners."""
    fp = c.params.get("FORCE_PLATFORM", {})
    if c.analog is None or "CHANNEL" not in fp:
        return np.zeros((c.n_frames, 0)), np.zeros((0, 4, 3))
    ch = np.asarray(fp["CHANNEL"].value).reshape(-1, 6)
    corners = np.asarray(fp["CORNERS"].value, float).reshape(-1, 4, 3)
    spf = int(round(c.analog_rate / c.point_rate))
    fz = np.abs(c.analog[:, ch[:, 2] - 1])  # Fz is the 3rd channel of each plate
    nf = min(c.n_frames, len(fz) // spf)
    fz = fz[: nf * spf].reshape(nf, spf, -1).mean(1)
    # Remove each plate's offset: plates are unloaded most of the trial, so the
    # median is the baseline. Plates that never carry 100 N are treated as unused.
    fz = fz - np.median(fz, axis=0)
    fz[:, fz.max(0) < 100] = 0
    return fz, corners


def clean_stance(side: str, fs_i: int, fo_i: int, foot: dict, fz: np.ndarray, corners: np.ndarray) -> bool:
    """True if the stance foot alone loads the plates it stands on, for the whole stance."""
    if fz.shape[1] == 0:
        return False
    other = "L" if side == "R" else "R"
    a, b = max(fs_i, 0), min(fo_i + 1, len(fz))
    loaded = fz[a:b] > LOAD_N  # (t, plates)

    def touching(s, p):
        """Foot s is on plate p: a foot marker inside the plate outline, at floor height
        and nearly still. The speed test stops a swinging foot that passes low over the
        plate (toe clearance is only 1-2 cm) from counting as contact."""
        hit = np.zeros(b - a, bool)
        for m in FOOT:
            xyz = foot[s + m]
            if not np.isfinite(xyz[:, 2]).any():
                continue
            floor = np.nanpercentile(xyz[:, 2], 5)
            near = xyz[a:b, 2] < floor + 30
            speed = np.hypot(*np.gradient(xyz[:, :2], axis=0).T) * POINT_RATE  # mm/s
            still = speed[a:b] < CONTACT_SPEED
            hit |= _inside(xyz[a:b, :2], corners[p], margin=20) & near & still
        return hit

    # Plates the stance foot stands on while they are loaded.
    used = [p for p in range(fz.shape[1]) if np.any(loaded[:, p] & touching(side, p))]
    if not used:
        return False
    for p in used:
        if np.any(loaded[:, p] & touching(other, p)):
            return False  # the other foot shares this plate
    # stance foot must be on a loaded plate at strike and just before foot off
    for k in (fs_i + 2, fo_i - 3):
        k = min(max(k, 0), len(fz) - 1)
        heel_or_toe = [foot[side + m][k, :2] for m in ("HEE", "TOE")]
        if not any(fz[k, p] > LOAD_N and any(_inside(xy[None], corners[p], 20)[0] for xy in heel_or_toe)
                   for p in used):
            return False
    return True


def process_trial(path: Path, group: str, subj: str, n: int) -> tuple[list[dict], list[dict]]:
    c = read_c3d(path)
    fs = c.point_rate
    labels = c.point_labels
    meta_rows, curves = [], []
    ev = c.events()
    if not ev:
        return [], []
    f0 = c.first_frame

    def frame(t):  # event time (s) -> 0-based index; Vicon frame k is at (k-1)/fs
        return int(round(t * fs)) + 1 - f0

    # Low-pass everything that will be used.
    filt = {}
    for s in "LR":
        for v in KINEMATICS + KINETICS:
            if s + v in labels:
                filt[s + v] = lowpass(c.points[:, labels.index(s + v), :3], fs)
        for m in FOOT:
            if s + m in labels:
                filt[s + m] = lowpass(c.marker(s + m), fs)
    com = lowpass(c.marker("CentreOfMass"), fs) if "CentreOfMass" in labels else None

    # EMG envelopes at analog rate, by muscle name.
    emg = {}
    if c.analog is not None:
        clean = [_clean(l) for l in c.analog_labels]
        rec = recovered_labels()
        for k in range(len(clean)):
            clean[k] = rec.get((subj, path.name, k), clean[k])
        for s in "LR":
            for m in MUSCLES:
                name = s + m
                if name in clean:
                    x = c.analog[:, clean.index(name)]
                    if EMG_STD_MIN < x.std() < EMG_NOISE_MAX:
                        emg[name] = emg_envelope(x, c.analog_rate)
    spf = int(round(c.analog_rate / fs))

    fz, corners = plate_forces(c)
    foot = {k: filt.get(k, np.full((c.n_frames, 3), np.nan)) for k in
            [s + m for s in "LR" for m in FOOT]}

    for side, ctx in (("L", "Left"), ("R", "Right")):
        strikes = sorted(frame(e["time"]) for e in ev if e["context"] == ctx and e["label"] == "Foot Strike")
        offs = sorted(frame(e["time"]) for e in ev if e["context"] == ctx and e["label"] == "Foot Off")
        for a, b in zip(strikes[:-1], strikes[1:]):
            dur = (b - a) / fs
            fo = [o for o in offs if a < o < b]
            if not (STRIDE_S[0] <= dur <= STRIDE_S[1]) or len(fo) != 1 or a < 0 or b >= c.n_frames:
                continue
            fo_i = fo[0]
            heel = foot[side + "HEE"]
            step = heel[b, :2] - heel[a, :2]
            length = float(np.hypot(*step)) if np.all(np.isfinite(step)) else np.nan
            direction = np.sign(step[0]) if np.isfinite(step[0]) and step[0] != 0 else 1.0
            clean_k = clean_stance(side, a, fo_i, foot, fz, corners)
            row = {"group": group, "subject": subj, "file": path.name, "side": side,
                   "start_s": (a + f0 - 1) / fs, "end_s": (b + f0 - 1) / fs,
                   "stride_time_s": dur, "stance_pct": 100 * (fo_i - a) / (b - a),
                   "stride_length_m": length / 1000, "speed_m_s": length / 1000 / dur,
                   "cadence_steps_min": 120 / dur, "clean_kinetics": clean_k,
                   "assisted": subj in ASSISTED}
            cur = {}
            for v in KINEMATICS:
                if side + v in filt:
                    cur[v] = resample(filt[side + v][a:b + 1], n)
            for v in KINETICS:
                if side + v in filt:
                    cur[v] = resample(filt[side + v][a:b + 1], n) if clean_k else np.full((n, 3), np.nan)
            if com is not None:
                seg = com[a:b + 1] - com[a]
                seg[:, :2] *= direction  # +x = walking direction, flip y with it
                cur["CentreOfMass"] = resample(seg, n)
            for m in MUSCLES:
                env = emg.get(side + m)
                if env is not None:
                    cur["EMG_" + m] = resample(env[a * spf:b * spf + 1, None], n)
            row["has_kinematics"] = bool(np.isfinite(cur.get("KneeAngles", np.nan * np.ones((1, 1)))).all())
            row["n_emg_muscles"] = sum(("EMG_" + m) in cur and np.isfinite(cur["EMG_" + m]).all() for m in MUSCLES)
            meta_rows.append(row)
            curves.append(cur)
    return meta_rows, curves


def run(root: Path, outdir: Path, n: int = 101) -> pd.DataFrame:
    outdir.mkdir(parents=True, exist_ok=True)
    all_meta = []
    for group, d in GROUP_DIRS.items():
        meta, curves = [], []
        for sdir in sorted(p for p in (root / d).iterdir() if p.is_dir()):
            subj = subject_id(group, sdir.name)
            for f in sorted(sdir.glob("*.c3d")):
                if is_static(group, f.name):
                    continue
                m, cv = process_trial(f, group, subj, n)
                meta += m
                curves += cv
        meta = pd.DataFrame(meta)
        # EMG: normalise to each subject's maximum per muscle over all strides.
        for m in MUSCLES:
            key = "EMG_" + m
            for (subj, side), idx in meta.groupby(["subject", "side"]).groups.items():
                vals = [curves[i][key] for i in idx if key in curves[i]]
                if not vals:
                    continue
                peak = np.nanmax(np.concatenate(vals))
                for i in idx:
                    if key in curves[i]:
                        curves[i][key + "_norm"] = curves[i][key] / peak if peak > 0 else curves[i][key] * np.nan
        keys = sorted({k for cv in curves for k in cv})
        arrays = {}
        for k in keys:
            width = next(cv[k].shape[1] for cv in curves if k in cv)
            arr = np.full((len(curves), n, width), np.nan, dtype=np.float32)
            for i, cv in enumerate(curves):
                if k in cv:
                    arr[i] = cv[k]
            arrays[k] = arr
        np.savez_compressed(outdir / f"{group}_strides.npz", **arrays)
        meta.insert(0, "stride_index", range(len(meta)))
        all_meta.append(meta)
        print(f"{group}: {len(meta)} strides from {meta.subject.nunique()} subjects")
    out = pd.concat(all_meta, ignore_index=True)
    out.to_csv(outdir / "strides.csv", index=False)
    return out


def load(group: str, outdir="processed") -> tuple[pd.DataFrame, dict]:
    """Stride table and curves for one group; row i of the table is index i of every array."""
    meta = pd.read_csv(Path(outdir) / "strides.csv")
    meta = meta[meta.group == group].reset_index(drop=True)
    data = dict(np.load(Path(outdir) / f"{group}_strides.npz"))
    return meta, data


def main(argv=None):
    argv = argv or sys.argv[1:]
    n = int(argv[argv.index("--points") + 1]) if "--points" in argv else 101
    pos = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--points")]
    root = Path(pos[0]) if pos else Path(".")
    outdir = Path(pos[1]) if len(pos) > 1 else root / "processed"
    run(root, outdir, n)


if __name__ == "__main__":
    main()
