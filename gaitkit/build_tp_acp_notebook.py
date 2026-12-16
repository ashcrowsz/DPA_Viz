"""Construit et exécute tp_acp_practical.ipynb (TP « Analyse de la marche humaine par ACP »).

Usage : python -m gaitkit.build_tp_acp_notebook
"""
import nbformat as nbf
from nbclient import NotebookClient

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
C = [
md("""# TP — Analyse de la marche humaine par ACP

21 postures (t = 1,00 à 2,00 s, pas de 0,05 s), 10 marqueurs 3D, fichier `50_StrokePiG/TVC03/BWA6.c3d` (100 Hz).
Le TP ne précise pas le sujet : TVC03 est celui utilisé dans le reste du projet, et ses 10 marqueurs sont valides aux 21 instants.

Démarche : lecture → P (21, 10, 3) ; centrage par posture → B ; Procrustes (rotation propre, sans échelle) sur la première posture → A ;
matrice M (21 × 30) ; moyenne µ et écarts C ; covariance S = CᵀC/(n−1) ; `eigh` ; scores ; reconstruction et erreur en mm.
Les fonctions sont dans `gaitkit/tp_acp.py`."""),
code("""import numpy as np, matplotlib.pyplot as plt
from pathlib import Path
from gaitkit.tp_acp import (MARKERS, SEGS, TRIAL, read_postures, kabsch, align, pairwise, to_matrix, from_matrix,
                            covariance, pca, reconstruct, recon_error)
np.set_printoptions(precision=3, suppress=True)
%matplotlib inline"""),
md("## Parties 1 et 2 — Préparer les 21 postures\n### Lecture"),
code("""P, t, frames, rate = read_postures(Path(TRIAL))
print('fréquence', rate, 'Hz ; P', P.shape)
print('images retenues', frames)
print('Q1 : valeurs par posture', P[0].size, '; séquence', P.size, '; à 1,50 s : image', frames[10], ', indice', 10)"""),
md("### Alignement : centrage par posture, puis Procrustes sur la première posture"),
code("""B, A, Rs = align(P)
print('barycentres de A, max |.| :', np.abs(A.mean(axis=1)).max())
print('distances conservées, écart max :', max(np.abs(pairwise(A[i]) - pairwise(P[i])).max() for i in range(21)))
print('det R :', np.round([np.linalg.det(r) for r in Rs], 6)[:5], '...')"""),
code("""fig, axs = plt.subplots(1, 3, figsize=(14, 4.4))
for ax, T, ttl in zip(axs, (P, B, A), ('Mesures brutes P', 'Centres superposés B', 'Après rotation A')):
    for X, c, lab in ((T[0], 'tab:blue', '1,00 s'), (T[20], 'tab:orange', '2,00 s')):
        for a, b in SEGS: ax.plot(X[[a, b], 0], X[[a, b], 1], color=c, lw=1.2)
        ax.scatter(X[:, 0], X[:, 1], color=c, s=12, label=lab); ax.scatter(*X.mean(0)[:2], marker='x', color=c, s=60)
    ax.set_aspect('equal'); ax.set_title(ttl); ax.set_xlabel('x (mm)'); ax.set_ylabel('y (mm)'); ax.legend(fontsize=8)
plt.tight_layout(); plt.show()"""),
code("""d = np.linalg.norm(A[0] - A[4], axis=1)
print('Q2 : moyenne des 10 distances 1,00–1,20 s =', round(d.mean(), 1), 'mm'); print(dict(zip(MARKERS, d.round(1))))
print('progression : barycentre brut', round(np.linalg.norm(P[20].mean(0) - P[0].mean(0)), 0), 'mm ; bassin',
      round(np.linalg.norm(P[20, 4:6].mean(0) - P[0, 4:6].mean(0)), 0), 'mm')"""),
md("""**Q2.** Il reste ~19 mm : l'alignement n'enlève que position et orientation, pas le changement de posture (jambes, bras).
Pour mesurer la progression dans la pièce, on prend les centres **bruts** dans P, de préférence le centre du bassin (LASI–RASI)."""),
md("## Parties 3 et 4 — Matrice M et posture moyenne"),
code("""M = to_matrix(A); assert np.allclose(from_matrix(M), A)
print('M', M.shape, '; Q3 : M[10, 21] =', M[10, 21], '= A[10, 7, 0] =', A[10, 7, 0])
mu, Cm, S, lam, V, scores = pca(M)
print('moyennes des colonnes de C, max |.| :', np.abs(Cm.mean(0)).max())
print('Q4 genou droit 1,50 s : aligné', A[10, 7], ' moyen', mu[21:24], ' écart', A[10, 7] - mu[21:24])
plt.figure(figsize=(8, 3)); plt.plot(t, M[:, 21], 'o-'); plt.xlabel('t (s)'); plt.ylabel('x genou droit (mm)'); plt.show()"""),
md("""**Q4.** z < 0 car l'origine du repère aligné est le barycentre des 10 marqueurs : le genou est en dessous.
Centrage 1 : par posture (moyenne sur les marqueurs, supprime le déplacement). Centrage 2 : par coordonnée (moyenne sur le temps, donne les écarts étudiés par l'ACP)."""),
md("## Partie 5A — Covariance à la main"),
code("""Cex = np.array([[-2, -1], [0, 0], [2, 1]], float)
print('Sex =\\n', covariance(Cex))
print('seconde colonne (1, 0, -1) :\\n', covariance(np.array([[-2, 1], [0, 0], [2, -1]], float)))"""),
md("**Q5.** La coordonnée 1 varie le plus (variance 4). Avec (1, 0, −1) : variance toujours 1, covariance −2."),
md("## Partie 5B — Quels marqueurs varient ensemble ?"),
code("""print('S', S.shape, 'symétrique :', np.allclose(S, S.T), '; écart à np.cov :', np.abs(S - np.cov(M, rowvar=False)).max())
disp = np.array([np.trace(S[3*m:3*m+3, 3*m:3*m+3]) for m in range(10)]); o = np.argsort(disp)[::-1]
jl, jr = 24, 27
r = S[jl, jr] / np.sqrt(S[jl, jl] * S[jr, jr])
print('classement :', [MARKERS[i] for i in o]); print('part des deux premiers :', round(100 * disp[o[:2]].sum() / disp.sum(), 1), '%')
print('var G', S[jl, jl].round(0), 'var D', S[jr, jr].round(0), 'cov', S[jl, jr].round(0), '(somme directe', (Cm[:, jl] @ Cm[:, jr] / 20).round(0), ') r =', r.round(3))
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
ax[0].barh([MARKERS[i] for i in o][::-1], disp[o][::-1], color='tab:gray'); ax[0].set_title('Dispersion 3D d_m (mm²)')
ax[1].scatter(Cm[:, jl], Cm[:, jr], c=t); ax[1].axhline(0, c='k', lw=.5); ax[1].axvline(0, c='k', lw=.5)
ax[1].set_xlabel('écart x cheville gauche (mm)'); ax[1].set_ylabel('écart x cheville droite (mm)'); ax[1].set_title(f'r = {r:.3f}')
plt.tight_layout(); plt.show()"""),
md("""**Q6.** Les chevilles sont les plus dispersées (54 % du total). r ≈ −0,99 : quand une cheville avance, l'autre recule presque d'autant,
ce qui confirme l'observation de la page 1. Repère : celui de la première posture, centré sur le corps (pas la pièce)."""),
md("## Partie 6A — Valeurs et vecteurs propres à la main"),
code("""l, v = np.linalg.eigh(covariance(Cex)); print('valeurs propres', l[::-1])
s1 = Cex @ np.array([2, 1]) / np.sqrt(5); s2 = Cex @ np.array([1, -2]) / np.sqrt(5)
print('scores axe 1 (A, B, D)', s1, ' variance', s1.var(ddof=1), '; axe 2', s2)"""),
md("**Q7.** A = −√5, B = 0, D = +√5, variance 5 = λ₁. Axe 2 : scores nuls, les trois points sont alignés sur (2, 1)."),
md("## Partie 6B — Combien d'axes ?"),
code("""p = 100 * lam / lam.sum(); cum = np.cumsum(p)
print('VᵀV = I :', np.abs(V.T @ V - np.eye(30)).max(), '; SV = VΛ :', np.abs(S @ V - V * lam).max(), '; tr S, Σλ :', np.trace(S), lam.sum())
print('parts (%) :', p[:5].round(2)); print('cumul (%) :', cum[:5].round(2))
print('95 % :', np.searchsorted(cum, 95) + 1, 'axes ; 99 % :', np.searchsorted(cum, 99) + 1, 'axes ; rang de C :', np.linalg.matrix_rank(Cm))
plt.figure(figsize=(7, 3.5)); plt.plot(range(1, 31), cum, 'o-'); plt.axhline(95, ls='--', c='r'); plt.axhline(99, ls=':', c='r')
plt.xlim(0, 12); plt.xlabel("nombre d'axes"); plt.ylabel('% cumulé'); plt.show()"""),
md("""**Q8.** 2 axes pour 95 %, 3 pour 99 %. Les 21 lignes de C sont de somme nulle (colonnes centrées) : rang ≤ 20, donc au moins
30 − 20 = 10 valeurs propres nulles."""),
md("## Partie 7A — Interpréter un axe"),
code("""print('var des scores = λ :', np.abs(scores[:, :2].var(0, ddof=1) - lam[:2]).max())
i = np.argmin(scores[:, 0]); print('Q9 : PC1 minimal à', t[i], 's, score', scores[i, 0].round(1))
print('poids x chevilles : G', V[jl, 0].round(3), 'D', V[jr, 0].round(3), '→ +100 mm de PC1 :', (100 * V[[jl, jr], 0]).round(1), 'mm')
fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
ax[0].plot(t, A[:, 8, 0], 'o-', c='tab:green', label='cheville G x'); ax[0].plot(t, A[:, 9, 0], 'o-', c='tab:orange', label='cheville D x'); ax[0].legend()
ax[1].plot(t, scores[:, 0], 'o-', label='PC1'); ax[1].plot(t, scores[:, 1], 'o-', label='PC2'); ax[1].legend(); ax[1].set_xlabel('t (s)'); plt.show()
fig, axs = plt.subplots(1, 3, figsize=(12, 5), sharex=True, sharey=True)
for ax, c, ttl in zip(axs, (-1, 0, 1), ('µ − √λ₁ v₁', 'µ', 'µ + √λ₁ v₁')):
    X = from_matrix((mu + c * np.sqrt(lam[0]) * V[:, 0])[None])[0]
    for a, b in SEGS: ax.plot(X[[a, b], 0], X[[a, b], 2], 'k')
    ax.scatter(*X[8, [0, 2]], c='tab:green', s=50, zorder=3); ax.scatter(*X[9, [0, 2]], c='tab:orange', s=50, zorder=3)
    ax.set_title(ttl); ax.set_aspect('equal')
plt.show()"""),
md("**Q9.** PC1 décroît de +183 à −185 mm (minimum à 1,85 s) : c'est l'échange des jambes. +100 mm de PC1 recule la cheville gauche de ~47 mm et avance la droite de ~51 mm ; les trois dessins le confirment."),
md("## Partie 7B — Que perd-on en gardant deux scores ?"),
code("""e = {k: recon_error(A, reconstruct(mu, scores, V, k)) for k in (1, 2, 30)}
print('30 axes, erreur max :', e[30].max())
for i in (10, 15): print(f'{t[i]:.2f} s : PC1 {e[1][i]:.2f} mm, PC1+PC2 {e[2][i]:.2f} mm, gain {e[1][i]-e[2][i]:.2f} mm')
g = e[1] - e[2]; print('gain max à', t[g.argmax()], 's :', g.max().round(2), 'mm')
plt.figure(figsize=(9, 3.5)); plt.plot(t, e[1], 'o-', label='1 axe'); plt.plot(t, e[2], 'o-', label='2 axes')
plt.xlabel('t (s)'); plt.ylabel('erreur moyenne (mm)'); plt.legend(); plt.grid(alpha=.3); plt.show()"""),
md("""**Q10.** Le gain est maximal à 1,00 s. La part de variance expliquée est une moyenne sur toutes les coordonnées et tous les instants,
dominée par les grands mouvements des chevilles : elle peut coexister avec ~1 cm d'erreur à certains instants (début et fin de la seconde)."""),
code("""for name, X in (('P', P), ('B', B), ('A', A)):
    l = pca(to_matrix(X))[3]; print(f'{name} : variance totale {l.sum():8.0f} mm², PC1 {100*l[0]/l.sum():.1f} %')"""),
md("""**Q11.** La variance totale baisse (centrage puis rotation enlèvent progression et orientation) mais la part de PC1 augmente :
c'est un rapport, et ce qu'on enlève est de la variance « parasite » ; le mouvement des jambes domine davantage ce qui reste.

## Synthèse
1. **Marqueurs qui bougent le plus** : les chevilles (54 % de la dispersion), puis genou gauche et coudes ; le bassin bouge le moins.
2. **Une cheville avance, l'autre recule** : r ≈ −0,99 sur les x, dans le repère du corps.
3. **Deux ou trois nombres** : 2 scores gardent 98,3 % de la variance, 3 scores 99,7 % ; PC1 seul (94 %) est l'alternance des jambes.
4. **Erreur avec deux nombres** : 2 à 12 mm selon l'instant, non uniforme.

Limites : une seule seconde de marche (≈ un pas) d'un seul sujet post-AVC ; 21 postures pour 30 variables."""),
]
nb = nbf.v4.new_notebook(cells=C, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": "."}}).execute()
nbf.write(nb, "tp_acp_practical.ipynb")
print("ok", sum(o.get("output_type") == "error" for c in nb.cells if c.cell_type == "code" for o in c.outputs), "errors")
