import sys
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

root = Path(sys.argv[1])
nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))  # noqa: E731
code = lambda s: C.append(nbf.v4.new_code_cell(s))  # noqa: E731

md(r"""# Practical: aligning two skeletons with Procrustes (Kabsch–Umeyama)

We take two skeletons made of the same $N$ markers, $X$ (source) and $Y$ (target), each an $N \times 3$ array (one marker per row).
We look for the **scale $s$, rotation $R$ and translation $t$** that best map $X$ onto $Y$:

$$\min_{s,R,t} \sum_i \lVert y_i - (s R x_i + t) \rVert^2$$

| Step | Formula |
|---|---|
| 1. Centroids | $\bar x = \frac1N\sum_i x_i,\quad \bar y = \frac1N\sum_i y_i$ |
| 2. Centre | $X_0 = X - \bar x,\quad Y_0 = Y - \bar y$ |
| 3. Cross-covariance | $H = Y_0^\top X_0 \quad (3\times 3)$ |
| 4. SVD | $H = U \Sigma V^\top$ |
| 5. Rotation | $R = U V^\top$; if $\det R < 0$ it is a reflection: $D = \mathrm{diag}(1,1,-1)$, $R = U D V^\top$ |
| 6. Scale | $s = \mathrm{tr}(D\Sigma) / \lVert X_0 \rVert_F^2$ |
| 7. Translation | $t = \bar y - s R \bar x$ |

The aligned source is $\hat X = s X R^\top + t$ (row form of $sRx+t$). The data is the gait dataset of Van Criekinge et al. (2023), with marker positions in mm.""")

code(r"""import numpy as np, matplotlib.pyplot as plt
from pathlib import Path
from gaitkit.procrustes import (similarity_align, rotation_angle_deg, random_transform, skeleton, trial_frames,
                                common, figure_alignment, draw_skeleton, equal_axes)
np.set_printoptions(precision=3, suppress=True)
ROOT = Path('.')
HEALTHY = ROOT / '138_HealthyPiG_10.05/SUBJ01/SUBJ1 (1).c3d'
STROKE = ROOT / '50_StrokePiG/TVC03/BWA6.c3d'""")

md("## 1. A skeleton\nThe Plug-in Gait markers of a healthy adult (SUBJ001) at the moment the right foot strikes the ground.")
code(r"""names, Y, f = skeleton(HEALTHY)
ok = np.isfinite(Y).all(1); names, Y = [m for m, k in zip(names, ok) if k], Y[ok]
print(f'{len(names)} markers at frame {f}:', ', '.join(names))
print('Y shape:', Y.shape)""")

md("## 2. Step by step on a known transform\nWe build $X$ from $Y$ with a rotation, scale and translation we choose, so we know the answer. The method must find it exactly.")
code(r"""rng = np.random.default_rng(0)
R_true, s_true, t_true = random_transform(rng)
X = (Y - t_true) @ R_true / s_true          # then Y = s_true * R_true x + t_true for every marker
print('true s =', round(s_true, 4), '| true angle =', round(rotation_angle_deg(R_true), 1), 'deg | true t =', t_true.round(1))""")
code(r"""# 1. centroids
mu_x, mu_y = X.mean(axis=0), Y.mean(axis=0)
# 2. centre
X0, Y0 = X - mu_x, Y - mu_y
# 3. cross-covariance
H = Y0.T @ X0
# 4. SVD
U, S, Vt = np.linalg.svd(H)
print('centroid X:', mu_x.round(1), '\ncentroid Y:', mu_y.round(1))
print('H =\n', H.round(0))
print('singular values Sigma:', S.round(0))""")
code(r"""# 5. rotation, with the reflection check
R = U @ Vt
print('det(U V^T) =', round(np.linalg.det(R), 6))
D = np.eye(3)
if np.linalg.det(R) < 0:
    D[2, 2] = -1
    R = U @ D @ Vt
# 6. scale
s = np.trace(np.diag(S) @ D) / np.sum(X0 ** 2)
# 7. translation
t = mu_y - s * R @ mu_x
X_hat = s * X @ R.T + t
print('R =\n', R)
print(f's = {s:.6f} (true {s_true:.6f})')
print('t =', t.round(3), '(true', t_true.round(3), ')')
print('max |R - R_true| =', np.abs(R - R_true).max())
print('RMSE after alignment =', np.sqrt(np.mean(np.sum((Y - X_hat) ** 2, axis=1))), 'mm')""")
md("The transform is recovered to rounding precision (around $10^{-13}$ mm). The function `similarity_align(X, Y)` in `gaitkit/procrustes.py` does exactly these seven steps.")

md("## 3. Why the determinant check matters\nIf $X$ is a **mirror image** of $Y$ (left and right swapped through a plane), the best orthogonal matrix $UV^\\top$ is a reflection ($\\det = -1$), not a rotation. A real body can't be mirrored, so we force a proper rotation with $D$. Here we mirror the skeleton in the x axis:")
code(r"""Xm = Y * np.array([-1, 1, 1])               # mirror image
H = (Y - Y.mean(0)).T @ (Xm - Xm.mean(0)); U, S, Vt = np.linalg.svd(H)
naive = U @ Vt
print('det(U V^T) without correction =', round(np.linalg.det(naive), 3), '-> a reflection')
out = similarity_align(Xm, Y)
print('det(R) with correction        =', round(np.linalg.det(out['R']), 3), '-> a proper rotation, reflection detected:', out['reflection'])
Xn = Xm.mean(0)
naive_fit = (Xm - Xm.mean(0)) @ naive.T + Y.mean(0)
print(f"RMSE with the reflection: {np.sqrt(np.mean(np.sum((Y - naive_fit)**2, 1))):.1f} mm (fits, but is physically impossible)")
print(f"RMSE with a true rotation: {out['rmse']:.1f} mm (the best a real rigid motion can do)")""")

md("## 4. A stroke survivor aligned onto a healthy adult\nTVC03 (stroke, 0.26 m/s) and SUBJ001 (healthy, 1.08 m/s), both at right foot strike. Left: the raw positions, in different places on the walkway, facing opposite ways. Middle: after the similarity alignment. Right: the distance left for each marker.")
code(r"""na, A, _ = skeleton(STROKE); nb, B, _ = skeleton(HEALTHY)
names2, Xs, Yh = common(na, A, nb, B)
out = similarity_align(Xs, Yh)
print(f"s = {out['s']:.3f}   rotation = {rotation_angle_deg(out['R']):.1f} deg   t = {out['t'].round(0)} mm   RMSE = {out['rmse']:.1f} mm")
figure_alignment(names2, Xs, Yh, out, 'TVC03 (stroke)', 'SUBJ001 (healthy)'); plt.show()""")
md("""**Reading it:**
- The **rotation of about 174°** means the two people walked the walkway in opposite directions. Procrustes removes that.
- **s ≈ 0.93**: TVC03's marker cloud is about 7% bigger, so it is shrunk to SUBJ001's size. TVC03 is 1.71 m tall and SUBJ001 is 1.58 m.
- After alignment the **trunk markers** (shoulders, C7, sternum, clavicle) are within 3–4 cm. The **hands, shins and feet** remain 15–25 cm apart, because at the same gait event the two people hold their limbs differently. What Procrustes can't remove is the actual difference in posture.""")

md("## 5. Same person, two different trials\nAs a baseline, align SUBJ001's skeleton in trial 1 onto the same moment in trial 2. The difference should be much smaller.")
code(r"""nc, Cc, _ = skeleton(ROOT / '138_HealthyPiG_10.05/SUBJ01/SUBJ1 (2).c3d')
names3, X2, Y2 = common(nc, Cc, nb, B)
o2 = similarity_align(X2, Y2)
print(f"SUBJ001 trial 2 -> trial 1: s = {o2['s']:.3f}, rotation = {rotation_angle_deg(o2['R']):.1f} deg, RMSE = {o2['rmse']:.1f} mm")
print(f"TVC03 -> SUBJ001:           s = {out['s']:.3f}, rotation = {rotation_angle_deg(out['R']):.1f} deg, RMSE = {out['rmse']:.1f} mm")""")

md("## 6. Through a whole stride\nNow align every frame of one TVC03 stride onto the SUBJ001 frame at the **same % of the stride**, from right foot strike to the next one. This gives a Procrustes distance (RMSE) over the gait cycle. We compare two choices of markers: the whole body, and the trunk and pelvis only, which removes the limbs' posture.")
code(r"""def stride(path, k=0):
    nm, P, fs, rate = trial_frames(path)
    a, b = fs[k], fs[k + 1]
    idx = np.linspace(a, b, 101).round().astype(int)
    return nm, P[idx]                      # (101, N, 3), one frame per % of stride

ns, Ps = stride(STROKE); nh, Ph = stride(HEALTHY)
TRUNK = ['C7', 'T10', 'CLAV', 'STRN', 'LSHO', 'RSHO', 'LASI', 'RASI']
curves = {'whole body': [], 'trunk + pelvis': []}
scales, angles = [], []
for p in range(101):
    nm, Xa, Ya = common(ns, Ps[p], nh, Ph[p])
    o = similarity_align(Xa, Ya); curves['whole body'].append(o['rmse']); scales.append(o['s']); angles.append(rotation_angle_deg(o['R']))
    sel = [i for i, m in enumerate(nm) if m in TRUNK]
    curves['trunk + pelvis'].append(similarity_align(Xa[sel], Ya[sel])['rmse'])

fig, ax = plt.subplots(1, 2, figsize=(13, 4))
for k, v in curves.items(): ax[0].plot(v, label=k)
ax[0].set_xlabel('% of stride (right foot strike to right foot strike)'); ax[0].set_ylabel('RMSE after alignment (mm)')
ax[0].set_title('TVC03 vs SUBJ001: shape difference over the stride'); ax[0].legend(); ax[0].grid(alpha=.3)
ax[1].plot(scales); ax[1].set_xlabel('% of stride'); ax[1].set_ylabel('scale s'); ax[1].set_title('Estimated scale over the stride'); ax[1].grid(alpha=.3)
plt.tight_layout(); plt.show()
print(f"mean RMSE: whole body {np.mean(curves['whole body']):.0f} mm, trunk + pelvis {np.mean(curves['trunk + pelvis']):.0f} mm;"
      f" scale {np.mean(scales):.3f} ± {np.std(scales):.3f}")""")
md("""**Reading it:**
- **Trunk and pelvis** stay within about 3 cm through the whole stride, so the two upper bodies have nearly the same shape. The large whole-body distance comes from the limbs.
- The **whole-body distance peaks at the foot strikes** (0%, about 50% and 100%), when the legs are spread furthest apart: SUBJ001 takes long steps (1.1 m stride) and TVC03 very short ones. It is **smallest around 35% and 80%**, when the legs pass each other and both people stand most upright.
- The **scale is not constant**: it ranges from about 0.90 to 0.94 and dips when the stroke survivor's limbs are spread out. The scale fits the spread of the whole marker cloud, so it mixes body size with posture. To measure size alone, fit the scale on rigid markers (trunk and pelvis) and then apply it to the whole body.""")

md("## 7. Overlay at a few moments of the stride")
code(r"""fig = plt.figure(figsize=(16, 4.5))
for j, p in enumerate([0, 25, 50, 75]):
    nm, Xa, Ya = common(ns, Ps[p], nh, Ph[p]); o = similarity_align(Xa, Ya)
    ax = fig.add_subplot(1, 4, j + 1, projection='3d')
    draw_skeleton(ax, nm, o['X_hat'], 'tab:red', 'TVC03 aligned'); draw_skeleton(ax, nm, Ya, 'tab:blue', 'SUBJ001', alpha=.7)
    equal_axes(ax, o['X_hat'], Ya); ax.view_init(10, -60); ax.set_title(f"{p}% of stride, RMSE {o['rmse']:.0f} mm")
    if j == 0: ax.legend(fontsize=8)
plt.tight_layout(); plt.show()""")

md("""## What to take from this practical
- **Procrustes separates *where* and *how big* from *what shape*.** The translation, rotation and scale explain where someone is on the walkway, which way they face and how tall they are. The residual is the difference in posture.
- **The determinant check** keeps the solution a real rotation. Without it, a left–right mirror image could be "aligned" perfectly, which no body can do.
- **Uses for this dataset:**
  - Compare postures between people at the same gait phase.
  - Measure how far a stroke survivor's posture is from a healthy average (align everyone onto a mean skeleton: generalised Procrustes).
  - Check that the same person repeats the same posture from trial to trial.
  - Put all walkers in one shared frame before averaging or animating them together.
- **The scale depends on posture**, not only on body size, when limb markers are included (section 6).\n- **Limits:** Procrustes treats all markers as one rigid shape. A large residual doesn't say *which joint* differs, only which markers end up far apart. Joint angles answer that question.""")

nb.cells = C
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(root)}}).execute()
nbf.write(nb, root / "procrustes_practical.ipynb")
errs = [o for c in nb.cells if c.cell_type == "code" for o in c.get("outputs", []) if o.get("output_type") == "error"]
print("cells", len(nb.cells), "errors", len(errs))
for c in nb.cells:
    if c.cell_type == "code":
        for o in c.get("outputs", []):
            if o.get("output_type") == "stream":
                print(o["text"][:600])
