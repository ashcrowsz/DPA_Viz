"""Per-channel EMG statistics and diagnostic plots, for choosing activity cut-offs.

Usage:  python -m gaitkit.emgcheck [DATA_ROOT] [OUT_DIR]
Writes emg_channels.csv, emg_std_hist.png and emg_examples.png to OUT_DIR.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .c3dio import read_c3d
from .inventory import HF_MIN, MUSCLES, _clean, is_static, subject_id


def envelope(x: np.ndarray, fs: float, win_s: float = 0.05) -> np.ndarray:
    x = np.abs(x - np.mean(x))
    n = max(1, int(win_s * fs))
    return np.convolve(x, np.ones(n) / n, mode="same")


def hf_fraction(x: np.ndarray, fs: float, cut: float = 20.0) -> float:
    """Share of signal power above `cut` Hz. Surface EMG sits mostly in 20-300 Hz;
    movement artefact and non-EMG analog devices sit below it."""
    x = x - x.mean()
    p = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / fs)
    tot = p[f > 0].sum()
    return float(p[f > cut].sum() / tot) if tot > 0 else np.nan


def channel_stats(root: Path) -> pd.DataFrame:
    rows = []
    for group, gdir in (("healthy", root / "138_HealthyPiG_10.05"), ("stroke", root / "50_StrokePiG")):
        for sdir in sorted(p for p in gdir.iterdir() if p.is_dir()):
            subj = subject_id(group, sdir.name)
            for f in sorted(sdir.glob("*.c3d")):
                if is_static(group, f.name):
                    continue
                c = read_c3d(f)
                if c.analog is None:
                    continue
                for i, lab in enumerate(c.analog_labels):
                    name = _clean(lab)
                    if name.startswith(("F", "M")) and name[-1].isdigit() and len(name) <= 3:
                        continue  # force-plate channel
                    if "Footswitch" in name:
                        continue
                    x = c.analog[:, i]
                    env = envelope(x, c.analog_rate)
                    p50, p95 = np.percentile(env, [50, 95])
                    rows.append({"group": group, "subject": subj, "file": f.name, "channel": name,
                                 "is_muscle_label": name in MUSCLES, "std": float(x.std()),
                                 "burst_ratio": float(p95 / p50) if p50 > 0 else np.nan,
                                 "hf_frac": hf_fraction(x, c.analog_rate)})
    return pd.DataFrame(rows)


def plot_hist(df: pd.DataFrame, out: Path, lo: float, hi: float) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    bins = np.logspace(-4, 0.5, 90)
    for lab, sub, col in (("muscle-labelled", df[df.is_muscle_label], "#2a6fdb"),
                          ("number-only label", df[~df.is_muscle_label], "#d9822b")):
        axes[0].hist(sub["std"], bins=bins, alpha=0.6, label=lab, color=col)
    axes[0].set_xscale("log")
    for v in (lo, hi):
        axes[0].axvline(v, color="k", ls="--", lw=1)
    axes[0].set(xlabel="channel std (V, log)", ylabel="channels (all walking trials)",
                title="EMG channel amplitude")
    axes[0].legend(frameon=False)
    m = df[df["std"] > 0]
    axes[1].scatter(m["std"], m["hf_frac"], s=4, alpha=0.3,
                    c=np.where(m.is_muscle_label, "#2a6fdb", "#d9822b"))
    axes[1].set_xscale("log")
    for v in (lo, hi):
        axes[1].axvline(v, color="k", ls="--", lw=1)
    axes[1].axhline(HF_MIN, color="k", ls=":", lw=1)
    axes[1].set(xlabel="channel std (V, log)", ylabel="share of power above 20 Hz",
                title="Amplitude vs frequency content")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)


def plot_examples(root: Path, df: pd.DataFrame, out: Path) -> None:
    """Raw traces for channels picked across the std range."""
    targets = [0.0015, 0.004, 0.006, 0.01, 0.03, 0.1, 0.3, 1.1]
    picks = []
    for t in targets:
        i = (np.log(df["std"].clip(lower=1e-6)) - np.log(t)).abs().idxmin()
        picks.append(df.loc[i])
    fig, axes = plt.subplots(len(picks), 1, figsize=(12, 1.6 * len(picks)), sharex=True)
    for ax, r in zip(axes, picks):
        gdir = "138_HealthyPiG_10.05" if r.group == "healthy" else "50_StrokePiG"
        folder = next(p for p in (root / gdir).iterdir()
                      if p.is_dir() and subject_id(r.group, p.name) == r.subject)
        c = read_c3d(folder / r.file)
        idx = [_clean(l) for l in c.analog_labels].index(r.channel)
        x = c.analog[:, idx]
        t = np.arange(len(x)) / c.analog_rate
        ax.plot(t, x - x.mean(), lw=0.4, color="#333")
        ax.plot(t, envelope(x, c.analog_rate), lw=1, color="#d62728")
        ax.set_ylabel(f"{r['std']:.4f} V", rotation=0, ha="right", va="center", fontsize=8)
        ax.set_title(f"{r.subject} {r.file} ch {r.channel}  burst={r.burst_ratio:.1f}",
                     fontsize=8, loc="left")
    axes[-1].set_xlabel("time (s)")
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    plt.close(fig)


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path(argv[0]) if argv else Path(".")
    outdir = Path(argv[1]) if len(argv) > 1 else root / "inventory"
    outdir.mkdir(parents=True, exist_ok=True)
    csv = outdir / "emg_channels.csv"
    df = pd.read_csv(csv) if csv.exists() and "--cached" in argv else channel_stats(root)
    df.to_csv(csv, index=False)
    from .inventory import EMG_NOISE_MAX, EMG_STD_MIN
    plot_hist(df, outdir / "emg_std_hist.png", EMG_STD_MIN, EMG_NOISE_MAX)
    plot_examples(root, df, outdir / "emg_examples.png")
    print(f"{len(df)} channels; wrote plots to {outdir}")


if __name__ == "__main__":
    main()
