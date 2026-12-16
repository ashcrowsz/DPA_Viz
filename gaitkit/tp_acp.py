"""TP « Analyse de la marche humaine par ACP » (M. Daoudi) sur BWA6.c3d (TVC03).

21 postures (t = 1 + 0,05 i s, i = 0..20), 10 marqueurs en 3D. Étapes :
lecture -> P (21,10,3) ; centrage par posture -> B ; Procrustes (rotation propre, sans échelle) sur la
première posture -> A ; matrice M (21,30) ; posture moyenne mu et écarts C ; covariance S = CᵀC/(n-1) ;
valeurs/vecteurs propres (eigh) ; scores ; reconstruction avec k axes et erreur en mm ; ACP de P, B et A.

Usage :  python -m gaitkit.tp_acp [DATA_ROOT] [OUT_DIR=tp_acp]
Écrit OUT_DIR/*.png, OUT_DIR/results.json et web/public/data/tp_acp.json (pour le site).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .c3dio import read_c3d

MARKERS = ["LSHO", "RSHO", "LELB", "RELB", "LASI", "RASI", "LKNE", "RKNE", "LANK", "RANK"]
SEGS = [(0, 1), (0, 2), (1, 3), (4, 5), (0, 4), (1, 5), (4, 6), (5, 7), (6, 8), (7, 9)]
TRIAL = "50_StrokePiG/TVC03/BWA6.c3d"


# ---------------------------------------------------------------- 1. lecture

def read_postures(path: Path):
    c = read_c3d(path)
    rate = c.point_rate
    t = 1 + 0.05 * np.arange(21)
    frames = np.round(t * rate).astype(int)          # origine des temps = première image (indice 0)
    for m in MARKERS:
        assert m in c.point_labels, f"marqueur absent : {m}"
    P = np.stack([c.marker(m)[frames, :3] for m in MARKERS], axis=1)   # (21, 10, 3)
    assert np.isfinite(P).all(), "mesure invalide à un instant retenu"
    return P, t, frames, rate


# ---------------------------------------------------------------- 2. alignement

def kabsch(X, Y):
    """Rotation propre R (sans échelle) minimisant ||Y - X Rᵀ|| pour X, Y déjà centrés (N, 3)."""
    H = Y.T @ X
    U, S, Vt = np.linalg.svd(H)
    D = np.eye(3)
    if np.linalg.det(U @ Vt) < 0:
        D[2, 2] = -1
    return U @ D @ Vt


def align(P):
    B = P - P.mean(axis=1, keepdims=True)            # centrage de chaque posture sur son barycentre
    A = np.empty_like(B)
    Rs = []
    for i in range(len(B)):
        R = kabsch(B[i], B[0])
        A[i] = B[i] @ R.T
        Rs.append(R)
    return B, A, np.array(Rs)


def pairwise(X):
    return np.linalg.norm(X[:, None] - X[None], axis=-1)


# ---------------------------------------------------------------- 3-7. ACP

def to_matrix(T3):            # (21, 10, 3) -> (21, 30)  : x1 y1 z1 x2 ... z10
    return T3.reshape(len(T3), -1)


def from_matrix(M):           # inverse
    return M.reshape(len(M), -1, 3)


def covariance(C):
    n = C.shape[0]
    return C.T @ C / (n - 1)


def pca(M):
    mu = M.mean(axis=0)
    C = M - mu
    S = covariance(C)
    lam, V = np.linalg.eigh(S)
    order = np.argsort(lam)[::-1]
    lam, V = lam[order], V[:, order]
    lam = np.where(lam < 0, 0.0, lam) if np.all(lam > -1e-8 * lam.max()) else lam
    scores = C @ V
    for j in range(V.shape[1]):               # orientation : premier score positif
        if scores[0, j] < 0:
            V[:, j] *= -1
            scores[:, j] *= -1
    return mu, C, S, lam, V, scores


def reconstruct(mu, scores, V, k):
    return mu + scores[:, :k] @ V[:, :k].T


def recon_error(A, Mk):
    return np.linalg.norm(A - from_matrix(Mk), axis=2).mean(axis=1)   # e_i = moyenne des 10 distances 3D


# ---------------------------------------------------------------- figures

def run(root: Path, out: Path, web_json: Path | None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out.mkdir(parents=True, exist_ok=True)
    R = {}
    P, t, frames, rate = read_postures(root / TRIAL)
    R["rate"] = rate
    R["frames"] = frames.tolist()
    # Q1
    R["Q1"] = {"valeurs_par_posture": 30, "valeurs_sequence": 21 * 30, "image_fichier_1_50s": int(frames[10]), "indice_selection_1_50s": 10}

    B, A, Rs = align(P)
    R["controle_barycentres_A_max"] = float(np.abs(A.mean(axis=1)).max())
    R["controle_distances_max"] = float(max(np.abs(pairwise(A[i]) - pairwise(P[i])).max() for i in range(21)))
    R["controle_det_R"] = [float(np.linalg.det(r)) for r in Rs][:3]
    # Q2
    d = np.linalg.norm(A[0] - A[4], axis=1)
    R["Q2"] = {"moyenne_distance_1_00_1_20_mm": float(d.mean()), "distances_par_marqueur": dict(zip(MARKERS, d.round(1).tolist())),
               "progression_barycentre_mm": float(np.linalg.norm(P[20].mean(0) - P[0].mean(0))),
               "progression_bassin_mm": float(np.linalg.norm(P[20, 4:6].mean(0) - P[0, 4:6].mean(0)))}

    M = to_matrix(A)
    assert np.allclose(from_matrix(M), A)
    # Q3 : genou droit (indice 7) -> colonnes 21, 22, 23 ; x du genou droit à 1,50 s = M[10, 21]
    R["Q3"] = {"colonnes_genou_droit": [21, 22, 23], "M_10_21": float(M[10, 21]), "A_10_7_0": float(A[10, 7, 0])}

    mu, C, S, lam, V, scores = pca(M)
    R["controle_C_moyenne_max"] = float(np.abs(C.mean(0)).max())
    # Q4
    R["Q4"] = {"aligne": A[10, 7].tolist(), "moyenne": mu[21:24].tolist(), "difference": (A[10, 7] - mu[21:24]).tolist()}
    # Q5 (exemple fictif)
    Cex = np.array([[-2, -1], [0, 0], [2, 1]], float)
    Sex = covariance(Cex)
    Cex2 = np.array([[-2, 1], [0, 0], [2, -1]], float)
    lam_ex, V_ex = np.linalg.eigh(Sex)
    sc = Cex @ np.array([2, 1]) / np.sqrt(5)
    R["Q5"] = {"Sex": Sex.tolist(), "Sex_colonne2_inversee": covariance(Cex2).tolist()}
    R["Q7"] = {"valeurs_propres": sorted(lam_ex.tolist(), reverse=True), "scores_axe1_A_B_D": sc.tolist(),
               "variance_scores_axe1": float(sc.var(ddof=1)), "scores_axe2": (Cex @ np.array([1, -2]) / np.sqrt(5)).tolist()}
    # contrôles covariance
    R["controle_S_symetrique"] = bool(np.allclose(S, S.T))
    R["controle_S_vs_numpy_cov"] = float(np.abs(S - np.cov(M, rowvar=False)).max())
    R["controle_diag_vs_var"] = float(np.abs(np.diag(S) - M.var(axis=0, ddof=1)).max())
    # Q6 : dispersion 3D par marqueur, corrélation des x des chevilles
    disp = np.array([np.trace(S[3 * m:3 * m + 3, 3 * m:3 * m + 3]) for m in range(10)])
    order = np.argsort(disp)[::-1]
    jl, jr = 3 * 8, 3 * 9
    cov_direct = float(np.sum(C[:, jl] * C[:, jr]) / 20)
    r = S[jl, jr] / np.sqrt(S[jl, jl] * S[jr, jr])
    R["Q6"] = {"dispersion_mm2": dict(zip(MARKERS, disp.round(1).tolist())), "classement": [MARKERS[i] for i in order],
               "part_deux_premiers_pct": float(100 * disp[order[:2]].sum() / disp.sum()),
               "var_LANK_x": float(S[jl, jl]), "var_RANK_x": float(S[jr, jr]), "cov": float(S[jl, jr]), "cov_somme_directe": cov_direct, "r": float(r)}
    # Q8
    p = 100 * lam / lam.sum()
    cum = np.cumsum(p)
    R["controle_V_orthonormee"] = float(np.abs(V.T @ V - np.eye(30)).max())
    R["controle_SV_VL"] = float(np.abs(S @ V - V * lam).max())
    R["controle_trace"] = [float(np.trace(S)), float(lam.sum())]
    R["Q8"] = {"part_pct": p.round(3).tolist(), "cumul_pct": cum.round(3).tolist(),
               "axes_95": int(np.searchsorted(cum, 95) + 1), "axes_99": int(np.searchsorted(cum, 99) + 1),
               "rang_C": int(np.linalg.matrix_rank(C)), "valeurs_quasi_nulles": int(np.sum(lam < 1e-9 * lam[0]))}
    R["controle_var_scores"] = float(np.abs(scores[:, :2].var(axis=0, ddof=1) - lam[:2]).max())
    # Q9
    imin = int(np.argmin(scores[:, 0]))
    w = {"LANK_x": float(V[jl, 0]), "RANK_x": float(V[jr, 0])}
    R["Q9"] = {"instant_min_PC1_s": float(t[imin]), "score_min": float(scores[imin, 0]), "poids": w,
               "effet_100mm": {"LANK_x": 100 * w["LANK_x"], "RANK_x": 100 * w["RANK_x"]}, "sqrt_lambda1": float(np.sqrt(lam[0]))}
    # Q10
    e = {k: recon_error(A, reconstruct(mu, scores, V, k)) for k in (1, 2, 30)}
    gain = e[1] - e[2]
    R["controle_reconstruction_30_axes_mm"] = float(e[30].max())
    R["Q10"] = {"e1": e[1].tolist(), "e2": e[2].tolist(),
                "table": {f"{t[i]:.2f}": {"PC1": float(e[1][i]), "PC1_PC2": float(e[2][i]), "gain": float(gain[i])} for i in (10, 15)},
                "instant_gain_max_s": float(t[int(np.argmax(gain))]), "gain_max_mm": float(gain.max()),
                "part_2_axes_pct": float(cum[1])}
    # Q11
    q11 = {}
    for name, X in (("P", P), ("B", B), ("A", A)):
        _, _, _, l, _, _ = pca(to_matrix(X))
        q11[name] = {"variance_totale_mm2": float(l.sum()), "part_PC1_pct": float(100 * l[0] / l.sum())}
    R["Q11"] = q11

    # ---------------- figures
    col = {"LANK": "tab:green", "RANK": "tab:orange"}
    def top(ax, X, c, lab):
        for a, b in SEGS:
            ax.plot(X[[a, b], 0], X[[a, b], 1], color=c, lw=1.2)
        ax.scatter(X[:, 0], X[:, 1], color=c, s=12, label=lab)
        ax.scatter(*X.mean(0)[:2], marker="x", color=c, s=60)
    fig, axs = plt.subplots(1, 3, figsize=(14, 4.4))
    for ax, T, ttl in zip(axs, (P, B, A), ("Mesures brutes P", "Centres superposés B", "Après rotation A")):
        top(ax, T[0], "tab:blue", "1,00 s"); top(ax, T[20], "tab:orange", "2,00 s")
        ax.set_aspect("equal"); ax.set_title(ttl); ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "fig1_alignement.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(15, 4))
    ax[0].plot(t, M[:, 21], "o-"); ax[0].set_title("x du genou droit (aligné)"); ax[0].set_xlabel("t (s)"); ax[0].set_ylabel("mm")
    ax[1].barh([MARKERS[i] for i in order][::-1], disp[order][::-1], color="tab:gray"); ax[1].set_title("Dispersion 3D d_m (mm²)")
    ax[2].scatter(C[:, jl], C[:, jr], c=t, cmap="viridis"); ax[2].axhline(0, color="k", lw=.5); ax[2].axvline(0, color="k", lw=.5)
    ax[2].set_xlabel("écart x cheville gauche (mm)"); ax[2].set_ylabel("écart x cheville droite (mm)"); ax[2].set_title(f"r = {r:.3f}")
    fig.tight_layout(); fig.savefig(out / "fig2_dispersion.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    ax[0].bar(np.arange(1, 31), p, color="tab:gray"); ax[0].set_xlabel("axe"); ax[0].set_ylabel("% variance"); ax[0].set_title("Valeurs propres (part)")
    ax[1].plot(np.arange(1, 31), cum, "o-"); ax[1].axhline(95, ls="--", c="tab:red"); ax[1].axhline(99, ls=":", c="tab:red")
    ax[1].set_xlabel("nombre d'axes"); ax[1].set_ylabel("% cumulé"); ax[1].set_title("Variance expliquée cumulée"); ax[1].set_xlim(0, 12)
    fig.tight_layout(); fig.savefig(out / "fig3_variance.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    ax[0].plot(t, A[:, 8, 0], "o-", color=col["LANK"], label="cheville gauche x"); ax[0].plot(t, A[:, 9, 0], "o-", color=col["RANK"], label="cheville droite x")
    ax[0].legend(); ax[0].set_ylabel("mm (repère aligné)")
    ax[1].plot(t, scores[:, 0], "o-", label="PC1"); ax[1].plot(t, scores[:, 1], "o-", label="PC2"); ax[1].legend(); ax[1].set_ylabel("score (mm)"); ax[1].set_xlabel("t (s)")
    fig.tight_layout(); fig.savefig(out / "fig4_scores.png", dpi=130); plt.close(fig)

    fig, axs = plt.subplots(1, 3, figsize=(14, 4.6), sharex=True, sharey=True)
    for ax, c, ttl in zip(axs, (-1, 0, 1), ("µ − √λ₁ v₁", "µ", "µ + √λ₁ v₁")):
        X = from_matrix((mu + c * np.sqrt(lam[0]) * V[:, 0])[None])[0]
        for a, b in SEGS:
            ax.plot(X[[a, b], 0], X[[a, b], 2], color="k", lw=1.2)
        ax.scatter(X[8, 0], X[8, 2], color=col["LANK"], s=50, zorder=3); ax.scatter(X[9, 0], X[9, 2], color=col["RANK"], s=50, zorder=3)
        ax.set_title(ttl); ax.set_aspect("equal"); ax.set_xlabel("x (mm)")
    axs[0].set_ylabel("z (mm)")
    fig.tight_layout(); fig.savefig(out / "fig5_mode_pc1.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, e[1], "o-", label="1 axe"); ax.plot(t, e[2], "o-", label="2 axes"); ax.set_xlabel("t (s)"); ax.set_ylabel("erreur moyenne (mm)")
    ax.legend(); ax.grid(alpha=.3); ax.set_title("Erreur de reconstruction")
    fig.tight_layout(); fig.savefig(out / "fig6_erreur.png", dpi=130); plt.close(fig)

    (out / "results.json").write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding="utf-8")
    if web_json:
        web = {"markers": MARKERS, "segs": SEGS, "t": t.tolist(), "P": P.round(2).tolist(), "B": B.round(2).tolist(), "A": A.round(3).tolist(),
               "mu": mu.tolist(), "lam": lam.tolist(), "V": V.tolist(), "scores": scores.tolist(), "results": R}
        web_json.write_text(json.dumps(web, separators=(",", ":")), encoding="utf-8")
    return R


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path(argv[0]) if argv else Path(".")
    out = Path(argv[1]) if len(argv) > 1 else root / "tp_acp"
    R = run(root, out, root / "web" / "public" / "data" / "tp_acp.json")
    print(json.dumps({k: v for k, v in R.items() if k != "Q10"}, indent=1, ensure_ascii=False)[:6000])
    print("Q10 table", json.dumps(R["Q10"]["table"]), "gain max", R["Q10"]["instant_gain_max_s"], R["Q10"]["gain_max_mm"])


if __name__ == "__main__":
    main()
