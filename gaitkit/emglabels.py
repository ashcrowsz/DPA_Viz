"""Infer muscle names for EMG channels that are named only by a number.

Usage:  python -m gaitkit.emglabels [DATA_ROOT] [OUT_DIR]
Writes emg_label_map.csv (one row per trial and analog channel that got a
muscle name) and emg_label_validation.csv to OUT_DIR.

Rules, in order of confidence:
  1. "same_subject": another trial of the same subject has the same analog
     channel list length and a muscle name at that index, and no trial of
     that subject disagrees.
  2. "neighbour": the nearest subject (by number, same group, max 5 away) whose
     layout has the same channel count, agrees with every muscle name this
     trial already has, and names the channel.
Recovered names are accepted only when the channel looks like EMG
(std between the inventory cut-offs and >= HF_MIN power above 20 Hz is not
required, since heel-strike artefact is common; see `plausible`).
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from .c3dio import read_c3d
from .inventory import EMG_NOISE_MAX, EMG_STD_MIN, MUSCLES, _clean, is_static, subject_id

# Alternative spellings seen in the files.
EXTRA_ALIASES = {"RBF2": "RBF", "RBF1": "RBF", "LBF1": "LBF", "LBF2": "LBF",
                 "RTIA": "RTA", "LTIA": "LTA"}
GROUP_DIRS = {"healthy": "138_HealthyPiG_10.05", "stroke": "50_StrokePiG"}


def muscle_name(label: str) -> str | None:
    lab = _clean(label)
    lab = EXTRA_ALIASES.get(lab, lab)
    return lab if lab in MUSCLES else None


def is_numbered(label: str) -> bool:
    return _clean(label).isdigit()


def scan(root: Path) -> pd.DataFrame:
    """One row per walking trial with its analog labels and per-channel std."""
    rows = []
    for group, d in GROUP_DIRS.items():
        for sdir in sorted(p for p in (root / d).iterdir() if p.is_dir()):
            subj = subject_id(group, sdir.name)
            num = int(re.search(r"\d+", sdir.name).group())
            for f in sorted(sdir.glob("*.c3d")):
                if is_static(group, f.name):
                    continue
                c = read_c3d(f)
                std = c.analog.std(0) if c.analog is not None else np.array([])
                rows.append({"group": group, "subject": subj, "num": num, "path": str(f),
                             "file": f.name, "labels": list(c.analog_labels), "std": std})
    return pd.DataFrame(rows)


def layout(labels: list[str]) -> dict[int, str]:
    return {i: m for i, l in enumerate(labels) if (m := muscle_name(l))}


def plausible(std: float) -> bool:
    return EMG_STD_MIN < std < EMG_NOISE_MAX


def infer(trials: pd.DataFrame, hide: dict | None = None, only=None,
          base_layouts: dict | None = None) -> pd.DataFrame:
    """Return proposed names. `hide` maps trial index -> set of channel indices whose
    names are removed first (used for leave-one-out validation). `only` limits which
    trials get proposals; `base_layouts` lets callers reuse precomputed layouts."""
    hide = hide or {}
    base = base_layouts if base_layouts is not None else {i: layout(r.labels) for i, r in trials.iterrows()}
    lay = dict(base)
    for i, ks in hide.items():
        lay[i] = {k: m for k, m in base[i].items() if k not in ks}
    out = []
    by_subj = defaultdict(list)
    for i, r in trials.iterrows():
        by_subj[(r.group, r.subject)].append(i)
    rows = trials.loc[list(only)] if only is not None else trials
    for i, r in rows.iterrows():
        n = len(r.labels)
        targets = [k for k, l in enumerate(r.labels)
                   if (is_numbered(l) or k in hide.get(i, ())) and k not in lay[i]]
        if not targets:
            continue
        known = set(lay[i].values())
        # Tier 1: same subject, same channel count.
        peers = [j for j in by_subj[(r.group, r.subject)] if j != i and len(trials.at[j, "labels"]) == n]
        # Tier 2: neighbouring subjects whose layout agrees with every known name here.
        neigh = []
        for j, q in trials[(trials.group == r.group) & (trials.subject != r.subject)].iterrows():
            if len(q.labels) != n or abs(q.num - r.num) > 5:
                continue
            if all(lay[j].get(k) == m for k, m in lay[i].items()):
                neigh.append((abs(q.num - r.num), j))
        neigh = [j for _, j in sorted(neigh)]
        for k in targets:
            cand, source = None, None
            votes = {lay[j][k] for j in peers if k in lay[j]}
            if len(votes) == 1:
                cand, source = votes.pop(), "same_subject"
            else:
                for j in neigh:
                    if k in lay[j]:
                        cand, source = lay[j][k], "neighbour"
                        break
            if cand is None or cand in known:
                continue
            std = float(r["std"][k]) if k < len(r["std"]) else np.nan
            out.append({"trial": i, "subject": r.subject, "file": r.file, "channel_index": k,
                        "original_label": r.labels[k], "muscle": cand, "source": source,
                        "std": std, "looks_like_emg": plausible(std)})
            known.add(cand)
    return pd.DataFrame(out)


def validate(trials: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Hide the known names of one trial at a time and check whether they come back."""
    rows = []
    base = {i: layout(r.labels) for i, r in trials.iterrows()}
    for i, r in trials.iterrows():
        L = base[i]
        if len(L) < 10:
            continue
        pred = infer(trials, hide={i: set(L)}, only=[i], base_layouts=base)
        if pred.empty:
            pred = pd.DataFrame(columns=["trial", "channel_index", "muscle", "source"])
        pred = pred[pred.trial == i].set_index("channel_index")
        for k, truth in L.items():
            got = pred.loc[k] if k in pred.index else None
            rows.append({"subject": r.subject, "file": r.file, "channel_index": k, "truth": truth,
                         "predicted": None if got is None else got.muscle,
                         "source": None if got is None else got.source})
    return pd.DataFrame(rows)


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path(argv[0]) if argv else Path(".")
    outdir = Path(argv[1]) if len(argv) > 1 else root / "inventory"
    outdir.mkdir(parents=True, exist_ok=True)
    trials = scan(root)
    m = infer(trials)
    m.drop(columns="trial").to_csv(outdir / "emg_label_map.csv", index=False)
    print(f"proposed names for {len(m)} channels in {m.file.nunique() if len(m) else 0} trials")
    print(m.groupby("source").looks_like_emg.agg(["size", "sum"]).rename(columns={"sum": "looks_like_emg"}))
    if "--validate" in argv:
        v = validate(trials)
        v.to_csv(outdir / "emg_label_validation.csv", index=False)
        for src, g in v.groupby(v.source.fillna("none")):
            acc = (g.predicted == g.truth).mean()
            print(f"validation {src:12s}: {len(g):5d} channels, accuracy {acc:.1%}")


if __name__ == "__main__":
    main()
