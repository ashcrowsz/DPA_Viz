"""Similarity Procrustes alignment of two skeletons (Kabsch / Umeyama), in plain numpy.

Given two sets of the same N markers, X (source) and Y (target), each of shape (N, 3), find the
scale s, rotation R and translation t that best map X onto Y in the least-squares sense:

    minimise  sum_i || y_i - (s R x_i + t) ||^2

Steps (rows are points, ^T is the transpose):
    1. centroids        mu_X = mean(X),  mu_Y = mean(Y)
    2. centre           X0 = X - mu_X,   Y0 = Y - mu_Y
    3. cross-covariance H = Y0^T X0                     (3 x 3)
    4. SVD              H = U Sigma V^T
    5. rotation         R = U V^T; if det(R) < 0 (a reflection), flip the last axis:
                        D = diag(1, 1, -1),  R = U D V^T
    6. scale            s = tr(D Sigma) / ||X0||_F^2    (D = identity when there was no reflection)
    7. translation      t = mu_Y - s R mu_X
    aligned X:          X_hat = s X R^T + t             (row form of s R x + t)

Usage:  python -m gaitkit.procrustes [DATA_ROOT] [OUT_DIR=procrustes]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from .c3dio import read_c3d
from .viz3d import SEGMENTS


def similarity_align(X: np.ndarray, Y: np.ndarray, allow_scale: bool = True) -> dict:
    """Best s, R, t with Y ~ s R X + t. X, Y: (N, 3) arrays of matching points, without NaN."""
    X, Y = np.asarray(X, float), np.asarray(Y, float)
    assert X.shape == Y.shape and X.shape[1] == 3, "X and Y must both be (N, 3)"
    mu_x, mu_y = X.mean(0), Y.mean(0)                 # 1. centroids
    X0, Y0 = X - mu_x, Y - mu_y                       # 2. centre
    H = Y0.T @ X0                                     # 3. cross-covariance (3 x 3)
    U, S, Vt = np.linalg.svd(H)                       # 4. H = U diag(S) V^T
    D = np.eye(3)
    if np.linalg.det(U @ Vt) < 0:                     # 5. reflection -> correct the last axis
        D[2, 2] = -1
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / np.sum(X0 ** 2) if allow_scale else 1.0   # 6. scale
    t = mu_y - s * R @ mu_x                           # 7. translation
    X_hat = s * X @ R.T + t
    res = np.linalg.norm(Y - X_hat, axis=1)
    return {"s": s, "R": R, "t": t, "U": U, "S": S, "Vt": Vt, "reflection": bool(D[2, 2] < 0),
            "mu_x": mu_x, "mu_y": mu_y, "X_hat": X_hat, "residual": res, "rmse": float(np.sqrt(np.mean(res ** 2)))}


def rotation_angle_deg(R: np.ndarray) -> float:
    """Angle of the rotation R about its axis, in degrees."""
    return float(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))))


def random_transform(rng: np.random.Generator):
    """A random rotation (via QR), scale and translation, for testing."""
    Q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    Q = Q @ np.diag(np.sign(np.diag(r)))
    if np.linalg.det(Q) < 0:
        Q[:, 0] *= -1
    return Q, rng.uniform(0.5, 2.0), rng.normal(0, 500, 3)


# ---------------------------------------------------------------- skeletons from the dataset

MARKERS = sorted({m for seg in SEGMENTS for m in seg})


def skeleton(path: Path, event: str = "Foot Strike", context: str = "Right", which: int = 0):
    """Marker positions (mm) at the chosen gait event: returns (names, (N, 3) array, frame index)."""
    c = read_c3d(path)
    ev = sorted(e["time"] for e in c.events() if e["label"] == event and e["context"] == context)
    f = round(ev[min(which, len(ev) - 1)] * c.point_rate) + 1 - c.first_frame if ev else c.n_frames // 2
    names = [m for m in MARKERS if m in c.point_labels]
    P = np.stack([c.marker(m)[f, :3] for m in names])
    return names, P, f


def trial_frames(path: Path):
    """All frames of a trial for the shared markers: names, (F, N, 3), right-foot-strike frames, rate."""
    c = read_c3d(path)
    names = [m for m in MARKERS if m in c.point_labels]
    P = np.stack([c.marker(m)[:, :3] for m in names], axis=1)
    fs = sorted(round(e["time"] * c.point_rate) + 1 - c.first_frame for e in c.events()
                if e["label"] == "Foot Strike" and e["context"] == "Right")
    return names, P, fs, c.point_rate


def common(names_a, A, names_b, B):
    """Keep markers present and finite in both skeletons, in the same order."""
    keep = [m for m in names_a if m in names_b]
    A = np.stack([A[names_a.index(m)] for m in keep]); B = np.stack([B[names_b.index(m)] for m in keep])
    ok = np.isfinite(A).all(1) & np.isfinite(B).all(1)
    return [m for m, k in zip(keep, ok) if k], A[ok], B[ok]


# ---------------------------------------------------------------- figures

def draw_skeleton(ax, names, P, color, label=None, alpha=1.0, lw=1.8):
    idx = {m: i for i, m in enumerate(names)}
    first = True
    for a, b in SEGMENTS:
        if a in idx and b in idx:
            ax.plot(*P[[idx[a], idx[b]]].T, color=color, lw=lw, alpha=alpha, label=label if first else None)
            first = False
    ax.scatter(*P.T, color=color, s=8, alpha=alpha)


def equal_axes(ax, *arrays):
    pts = np.vstack(arrays); mid = (pts.max(0) + pts.min(0)) / 2; r = (pts.max(0) - pts.min(0)).max() / 2
    ax.set_xlim(mid[0] - r, mid[0] + r); ax.set_ylim(mid[1] - r, mid[1] + r); ax.set_zlim(mid[2] - r, mid[2] + r)
    ax.set_box_aspect((1, 1, 1)); ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)"); ax.set_zlabel("z (mm)")


def figure_alignment(names, X, Y, out, title_x="X (source)", title_y="Y (target)", png=None):
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(16, 5.6))
    ax = fig.add_subplot(1, 3, 1, projection="3d")
    draw_skeleton(ax, names, X, "tab:red", title_x); draw_skeleton(ax, names, Y, "tab:blue", title_y)
    ax.scatter(*out["mu_x"], color="tab:red", s=80, marker="X"); ax.scatter(*out["mu_y"], color="tab:blue", s=80, marker="X")
    equal_axes(ax, X, Y); ax.set_title("Before: raw positions (X = centroids)"); ax.legend(loc="upper left", fontsize=8)
    ax = fig.add_subplot(1, 3, 2, projection="3d")
    draw_skeleton(ax, names, out["X_hat"], "tab:red", "s R X + t"); draw_skeleton(ax, names, Y, "tab:blue", title_y, alpha=0.7)
    equal_axes(ax, out["X_hat"], Y)
    ax.set_title(f"After: s = {out['s']:.3f}, rotation {rotation_angle_deg(out['R']):.1f}°, RMSE {out['rmse']:.0f} mm")
    ax.legend(loc="upper left", fontsize=8)
    ax = fig.add_subplot(1, 3, 3)
    order = np.argsort(out["residual"])[::-1]
    ax.barh([names[i] for i in order][::-1], out["residual"][order][::-1], color="tab:gray")
    ax.axvline(out["rmse"], color="k", ls="--", lw=1, label=f"RMSE {out['rmse']:.0f} mm"); ax.legend(fontsize=8)
    ax.set_xlabel("distance after alignment (mm)"); ax.set_title("Residual per marker"); ax.tick_params(axis="y", labelsize=7)
    fig.tight_layout()
    if png:
        fig.savefig(png, dpi=130)
    return fig


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path(argv[0]) if argv else Path(".")
    out_dir = Path(argv[1]) if len(argv) > 1 else root / "procrustes"
    out_dir.mkdir(parents=True, exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")

    # 1. Check: a known transform must be recovered exactly.
    rng = np.random.default_rng(0)
    names, Y, _ = skeleton(root / "138_HealthyPiG_10.05/SUBJ01/SUBJ1 (1).c3d")
    names, Y = [m for m, k in zip(names, np.isfinite(Y).all(1)) if k], Y[np.isfinite(Y).all(1)]
    R0, s0, t0 = random_transform(rng)
    X = (Y - t0) @ R0 / s0                       # so that Y = s0 R0 X + t0 exactly
    out = similarity_align(X, Y)
    print(f"known transform: s err {abs(out['s'] - s0):.2e}, R err {np.abs(out['R'] - R0).max():.2e}, "
          f"t err {np.abs(out['t'] - t0).max():.2e} mm, RMSE {out['rmse']:.2e} mm")

    # 2. A stroke survivor aligned onto a healthy adult, both at right foot strike.
    na, A, _ = skeleton(root / "50_StrokePiG/TVC03/BWA6.c3d")
    nb, B, _ = skeleton(root / "138_HealthyPiG_10.05/SUBJ01/SUBJ1 (1).c3d")
    names, X, Y = common(na, A, nb, B)
    out = similarity_align(X, Y)
    figure_alignment(names, X, Y, out, "TVC03 (stroke)", "SUBJ001 (healthy)", out_dir / "tvc03_on_subj001.png")
    print(f"TVC03 -> SUBJ001: s {out['s']:.3f}, angle {rotation_angle_deg(out['R']):.1f} deg, RMSE {out['rmse']:.1f} mm,"
          f" reflection {out['reflection']}")


if __name__ == "__main__":
    main()
