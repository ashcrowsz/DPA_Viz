"""Per-subject gait metrics, mean curves, healthy reference values and plain-language readings.

Used by gaitkit.explorer. Needs processed/ from gaitkit.pipeline and inventory/ outputs.

Metrics are computed per stride, averaged per side, then per subject. The healthy
reference is the mean and SD over healthy subjects (left and right sides pooled for
side-specific measures). Interpretations compare a subject with that reference; they
describe the recording and are not a clinical assessment.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .pipeline import load

# Curves shown on the site: (key in npz, component, label, unit, kinetic?)
CURVES = [
    ("HipAngles", 0, "Hip flexion", "deg", False),
    ("KneeAngles", 0, "Knee flexion", "deg", False),
    ("AnkleAngles", 0, "Ankle dorsiflexion", "deg", False),
    ("PelvisAngles", 1, "Pelvic obliquity", "deg", False),
    ("NormalisedGRF", 2, "Vertical ground force", "% body weight", True),
    ("AnklePower", 2, "Ankle power", "W/kg", True),
    ("EMG_TA_norm", 0, "Tibialis anterior", "EMG, normalised", False),
    ("EMG_GAS_norm", 0, "Gastrocnemius", "EMG, normalised", False),
]

# Metric definitions: key -> (label, unit, decimals, side-specific?, higher-is-typical note)
METRICS = {
    "speed": ("Walking speed", "m/s", 2, False),
    "cadence": ("Cadence", "steps/min", 0, False),
    "stride_length": ("Stride length", "m", 2, False),
    "stride_time_cv": ("Stride time variability (CV)", "%", 1, False),
    "stance": ("Stance phase", "% of stride", 0, True),
    "knee_swing_peak": ("Peak knee flexion in swing", "deg", 0, True),
    "knee_rom": ("Knee range of motion", "deg", 0, True),
    "hip_rom": ("Hip range of motion", "deg", 0, True),
    "hip_extension": ("Peak hip extension", "deg", 0, True),
    "ankle_rom": ("Ankle range of motion", "deg", 0, True),
    "pelvis_obliquity_rom": ("Pelvic obliquity range", "deg", 1, True),
    "com_vertical": ("Centre-of-mass vertical excursion", "mm", 0, False),
    "ankle_power_peak": ("Peak ankle push-off power", "W/kg", 2, True),
    "grf_peak": ("Peak vertical ground force", "% body weight", 0, True),
}


def _stride_metrics(d: dict, i: int) -> dict:
    def comp(key, j):
        return d[key][i, :, j] if key in d else np.full(101, np.nan)
    knee, hip, ankle = comp("KneeAngles", 0), comp("HipAngles", 0), comp("AnkleAngles", 0)
    n = len(knee)
    out = {
        "knee_swing_peak": np.nanmax(knee[int(0.55 * n):]) if np.isfinite(knee).all() else np.nan,
        "knee_rom": np.ptp(knee) if np.isfinite(knee).all() else np.nan,
        "hip_rom": np.ptp(hip) if np.isfinite(hip).all() else np.nan,
        "hip_extension": -np.min(hip) if np.isfinite(hip).all() else np.nan,
        "ankle_rom": np.ptp(ankle) if np.isfinite(ankle).all() else np.nan,
    }
    pel = comp("PelvisAngles", 1)
    out["pelvis_obliquity_rom"] = np.ptp(pel) if np.isfinite(pel).all() else np.nan
    com = comp("CentreOfMass", 2)
    out["com_vertical"] = np.ptp(com) if np.isfinite(com).all() else np.nan
    pw, grf = comp("AnklePower", 2), comp("NormalisedGRF", 2)
    out["ankle_power_peak"] = np.nanmax(pw) if np.isfinite(pw).all() else np.nan
    out["grf_peak"] = np.nanmax(grf) if np.isfinite(grf).all() else np.nan
    return out


def subject_tables(outdir: Path = Path("processed")):
    """Return (metrics per subject, mean curves per subject and side)."""
    rows, curves = [], {}
    for group in ("healthy", "stroke"):
        meta, d = load(group, outdir)
        for i in range(len(meta)):
            if meta.at[i, "has_kinematics"]:
                meta.loc[i, list(_stride_metrics(d, i))] = list(_stride_metrics(d, i).values())
        k = meta[meta.has_kinematics]
        for subj, g in k.groupby("subject"):
            r = {"subject": subj, "group": group,
                 "speed": g.speed_m_s.median(), "cadence": g.cadence_steps_min.median(),
                 "stride_length": g.stride_length_m.median(),
                 "stride_time_cv": 100 * g.stride_time_s.std() / g.stride_time_s.mean(),
                 "com_vertical": g.com_vertical.mean(),
                 "n_strides": len(g), "n_clean": int(g.clean_kinetics.sum()),
                 "assisted": bool(g.assisted.any())}
            for side in "LR":
                gs = g[g.side == side]
                r[f"stance_{side}"] = gs.stance_pct.mean()
                for m in ("knee_swing_peak", "knee_rom", "hip_rom", "hip_extension", "ankle_rom",
                          "pelvis_obliquity_rom"):
                    r[f"{m}_{side}"] = gs[m].mean()
                for m in ("ankle_power_peak", "grf_peak"):
                    r[f"{m}_{side}"] = gs[m].mean()  # NaN unless a clean stride exists
                cs = {}
                for key, j, *_ in CURVES:
                    if key not in d:
                        continue
                    arr = d[key][gs.index.to_numpy(), :, j]
                    arr = arr[np.isfinite(arr).all(1)]
                    cs[key] = np.round(arr.mean(0), 3).tolist() if len(arr) else None
                curves[(subj, side)] = cs
            rows.append(r)
    return pd.DataFrame(rows), curves


def reference(df: pd.DataFrame, curves: dict) -> dict:
    """Healthy mean and SD per metric (sides pooled) and per curve point."""
    h = df[df.group == "healthy"]
    ref = {}
    for key, (_, _, _, sided) in METRICS.items():
        vals = pd.concat([h[f"{key}_L"], h[f"{key}_R"]]) if sided else h[key]
        vals = vals.dropna()
        ref[key] = {"mean": round(float(vals.mean()), 3), "sd": round(float(vals.std()), 3),
                    "p5": round(float(vals.quantile(0.05)), 3), "p95": round(float(vals.quantile(0.95)), 3)}
    ref_curves = {}
    for key, *_ in CURVES:
        arr = [np.array(c[key]) for (s, side), c in curves.items()
               if s.startswith("SUBJ") and c.get(key) is not None]
        if arr:
            a = np.vstack(arr)
            ref_curves[key] = {"mean": np.round(a.mean(0), 3).tolist(), "sd": np.round(a.std(0), 3).tolist()}
    return {"metrics": ref, "curves": ref_curves}


# ---------------------------------------------------------------- interpretation

def _z(v, ref):
    return (v - ref["mean"]) / ref["sd"] if ref["sd"] and np.isfinite(v) else np.nan


def interpret(r: dict, ref: dict) -> list[dict]:
    """Plain-language findings: list of {level: ok|note|flag, text}."""
    R = ref["metrics"]
    out = []
    sp = r.get("speed")
    if np.isfinite(sp):
        if sp < 0.4:
            band = "below 0.4 m/s, the range usually linked to walking mainly at home"
        elif sp < 0.8:
            band = "between 0.4 and 0.8 m/s, the range linked to limited walking in the community"
        else:
            band = "above 0.8 m/s, the range linked to independent walking in the community"
        pct = 100 * (sp / R["speed"]["mean"] - 1)
        lvl = "ok" if sp >= R["speed"]["p5"] else ("flag" if sp < 0.8 else "note")
        out.append({"level": lvl, "text": f"Walks at {sp:.2f} m/s ({pct:+.0f}% compared with the healthy average of "
                                          f"{R['speed']['mean']:.2f} m/s): {band}."})
    # Side differences
    stL, stR = r.get("stance_L"), r.get("stance_R")
    if np.isfinite(stL) and np.isfinite(stR):
        diff = stL - stR
        if abs(diff) >= 5:
            longer, shorter = ("left", "right") if diff > 0 else ("right", "left")
            out.append({"level": "flag", "text":
                        f"Asymmetric stepping: the {longer} leg stays on the ground for {max(stL, stR):.0f}% of the stride "
                        f"against {min(stL, stR):.0f}% for the {shorter}. People usually spend less time on a weaker leg, "
                        f"so the {shorter} side may be the more affected one."})
        elif max(stL, stR) > R["stance"]["p95"]:
            out.append({"level": "note", "text": f"Both legs stay on the ground longer than usual "
                                                 f"({stL:.0f}% / {stR:.0f}%; healthy about {R['stance']['mean']:.0f}%), "
                                                 f"which gives more time with both feet down for balance."})
        else:
            out.append({"level": "ok", "text": f"Stance time is balanced between legs ({stL:.0f}% / {stR:.0f}%)."})
    # Knee in swing
    kL, kR = r.get("knee_swing_peak_L"), r.get("knee_swing_peak_R")
    ref_k = R["knee_swing_peak"]
    low = [(s, v) for s, v in (("left", kL), ("right", kR)) if np.isfinite(v) and _z(v, ref_k) < -2]
    if low:
        txt = " and ".join(f"{s} {v:.0f}°" for s, v in low)
        out.append({"level": "flag", "text":
                    f"Reduced knee bend during swing ({txt}; healthy {ref_k['mean']:.0f} ± {ref_k['sd']:.0f}°). "
                    f"This 'stiff-knee' pattern makes it harder to clear the foot, and is often offset by hip hiking "
                    f"or swinging the leg outwards."})
    elif np.isfinite(kL) and np.isfinite(kR):
        out.append({"level": "ok", "text": f"Knee bends normally during swing ({kL:.0f}° / {kR:.0f}°)."})
    # Hip extension
    hL, hR = r.get("hip_extension_L"), r.get("hip_extension_R")
    ref_h = R["hip_extension"]
    lowh = [(s, v) for s, v in (("left", hL), ("right", hR)) if np.isfinite(v) and _z(v, ref_h) < -2]
    if lowh:
        def hipfmt(v):
            return f"{v:.0f}° extended" if v >= 0 else f"still {abs(v):.0f}° flexed"
        out.append({"level": "note", "text":
                    "Limited hip extension at the end of stance (at its most extended: " +
                    ", ".join(f"{s} {hipfmt(v)}" for s, v in lowh) +
                    f"; healthy about {ref_h['mean']:.0f}° extended). The leg doesn't trail behind the body, "
                    f"which shortens the step."})
    # Pelvis
    pL, pR = r.get("pelvis_obliquity_rom_L"), r.get("pelvis_obliquity_rom_R")
    ref_p = R["pelvis_obliquity_rom"]
    if any(np.isfinite(v) and _z(v, ref_p) > 2 for v in (pL, pR)):
        out.append({"level": "note", "text": f"Larger side-to-side pelvic tilt than usual "
                                             f"({np.nanmax([pL, pR]):.1f}°; healthy {ref_p['mean']:.1f}°), "
                                             f"which can be a sign of hip hiking to clear the swinging foot."})
    # Push-off
    aL, aR = r.get("ankle_power_peak_L"), r.get("ankle_power_peak_R")
    ref_a = R["ankle_power_peak"]
    have = [(s, v) for s, v in (("left", aL), ("right", aR)) if np.isfinite(v)]
    if have:
        lowa = [(s, v) for s, v in have if _z(v, ref_a) < -2]
        if lowa:
            out.append({"level": "flag", "text": "Weak ankle push-off (" + ", ".join(f"{s} {v:.1f} W/kg" for s, v in lowa) +
                        f"; healthy {ref_a['mean']:.1f} W/kg). Push-off is the main source of forward propulsion, "
                        f"so this goes together with slower walking."})
        else:
            out.append({"level": "ok", "text": "Ankle push-off power is within the healthy range (" +
                        ", ".join(f"{s} {v:.1f} W/kg" for s, v in have) + ")."})
    else:
        out.append({"level": "note", "text": "No clean force-plate strike was recorded, so push-off power and "
                                             "ground forces can't be shown for this person."})
    # Variability
    cv = r.get("stride_time_cv")
    if np.isfinite(cv) and cv > max(5, R["stride_time_cv"]["p95"]):
        out.append({"level": "note", "text": f"Stride timing varies from step to step (CV {cv:.1f}%; healthy "
                                             f"{R['stride_time_cv']['mean']:.1f}%), a marker of less automatic, "
                                             f"less stable walking."})
    if r.get("assisted"):
        out.append({"level": "note", "text": "Held a physiotherapist's hand while walking, so balance and speed "
                                             "are partly supported."})
    if r["group"] == "healthy" and all(f["level"] == "ok" for f in out):
        out.insert(0, {"level": "ok", "text": "All measures are within the range of the healthy group."})
    return out


def build_payloads(processed: Path = Path("processed")):
    df, curves = subject_tables(processed)
    ref = reference(df, curves)
    per_subject = {}
    for r in df.to_dict("records"):
        s = r["subject"]
        clean = {k: (None if isinstance(v, float) and not np.isfinite(v) else
                     (round(v, 3) if isinstance(v, float) else v)) for k, v in r.items()}
        per_subject[s] = {"metrics": clean, "findings": interpret(r, ref),
                          "curves": {side: curves.get((s, side), {}) for side in "LR"}}
    return df, ref, per_subject
