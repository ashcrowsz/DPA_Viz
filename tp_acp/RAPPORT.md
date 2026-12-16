# TP — Analyse de la marche humaine par ACP

Données : `50_StrokePiG/TVC03/BWA6.c3d` (Van Criekinge et al. 2023, survivant d'AVC), 100 Hz.
Code : [`gaitkit/tp_acp.py`](../gaitkit/tp_acp.py) (`python -m gaitkit.tp_acp`), NumPy + Matplotlib.
Résultats bruts : [`results.json`](results.json). Toutes les valeurs ci-dessous sortent de ce script.

> Plusieurs sujets ont un fichier BWA6.c3d. Le TP ne précisant pas lequel, j'ai pris TVC03, le sujet
> utilisé dans le reste du projet ; les 10 marqueurs y sont valides aux 21 instants.

## Démarche

| Étape | Ce qui est fait | Contrôle |
|---|---|---|
| 1. Lecture | Fréquence lue dans le C3D (100 Hz) ; tᵢ = 1 + 0,05 i s → images 100, 105, …, 200 ; 10 marqueurs choisis par nom → **P (21, 10, 3)** | présence des noms, aucune valeur manquante |
| 2. Alignement | **B** = chaque posture moins le barycentre de ses 10 marqueurs ; **A** = B tournée sur B[0] par Procrustes (Kabsch : H = Y₀ᵀX₀, SVD, D si det < 0), rotation propre, sans échelle | barycentres de A ≤ 9·10⁻¹⁴ mm ; distances inter-marqueurs conservées à 9·10⁻¹³ mm ; det R = 1 |
| 3. Matrice | **M (21 × 30)** = A.reshape(21, 30), ordre x₁ y₁ z₁ … z₁₀ ; inverse reshape(21, 10, 3) | M ↔ A identiques |
| 4. Moyenne | µ = moyenne de chaque colonne ; **C = M − µ** | moyennes des colonnes de C ≤ 9·10⁻¹⁴ |
| 5. Covariance | **S = CᵀC / (n − 1)** (30 × 30) | symétrique ; = `np.cov` à 9·10⁻¹³ ; diagonale = variances des colonnes |
| 6. Axes | `np.linalg.eigh(S)`, tri décroissant de λ et des colonnes de V | VᵀV = I (2·10⁻¹⁵) ; SV = V diag(λ) (4·10⁻¹²) ; tr S = Σλ = 22 631 mm² |
| 7. Scores | T = C V, signe choisi pour que le premier score soit positif | var(scores) = λ (4·10⁻¹²) |
| 8. Reconstruction | M̂⁽ᵏ⁾ = µ + Σⱼ≤ₖ aᵢⱼ vⱼᵀ ; erreur eᵢ = moyenne des 10 distances 3D | k = 30 → 3·10⁻¹⁴ mm |

## Réponses aux questions

**Q1.** Une posture = 10 × 3 = **30 valeurs** ; la séquence = 21 × 30 = **630 valeurs**. À 1,50 s : image **150** dans le fichier (indice 0 = première image), indice **10** dans la sélection.

**Q2.** Moyenne des 10 distances entre 1,00 s et 1,20 s après alignement : **19,1 mm** (de 5 mm pour la cheville droite à 33 mm pour le genou droit). Il reste un écart parce que l'alignement n'enlève que la position et l'orientation : la **posture** a changé (jambes et bras ont bougé). Pour mesurer la progression dans la pièce, il faut les centres **avant** centrage, dans P : barycentre brut (189 mm entre 1,00 et 2,00 s) ou mieux le centre du bassin (milieu LASI–RASI, 219 mm), moins sensible aux balancements des membres.

**Q3.** Genou droit = marqueur 7 → colonnes 21, 22, 23 ; son x à 1,50 s est **M[10, 21] = A[10, 7, 0] = 32,0 mm**.

**Q4.** Genou droit à 1,50 s : aligné (32,0 ; 170,2 ; −315,4) mm, moyen (29,5 ; 168,9 ; −315,9) mm, différence (2,5 ; 1,3 ; 0,5) mm. z est négatif car le repère aligné a pour origine le barycentre des 10 marqueurs (vers le bas du tronc) : le genou est en dessous. Les deux centrages diffèrent : le premier (étape 2) enlève à **chaque posture** son barycentre (moyenne sur les marqueurs, supprime le déplacement) ; le second (étape 4) enlève à **chaque coordonnée** sa moyenne dans le temps (moyenne sur les postures, donne les écarts à la posture moyenne étudiés par l'ACP).

**Q5.** Sex = [[4, 2], [2, 1]] : la coordonnée 1 varie le plus (variance 4). Si la seconde colonne centrée devient (1, 0, −1), sa variance reste **1** et la covariance devient **−2** (les deux colonnes varient alors en sens opposé).

**Q6.** Dispersion 3D dₘ (mm²) : **RANK 6368, LANK 5763**, LKNE 2321, RELB 2140, LELB 1857, RKNE 1641, RSHO 1048, LSHO 719, LASI 633, RASI 141. Les deux chevilles représentent **53,6 %** de la dispersion totale. Pour les x des chevilles : var G = 4762, var D = 5651, cov = −5142 mm² (identique en sommant les 21 produits), **r = −0,991**. Le signe négatif et la valeur proche de −1 confirment l'observation de la page 1 : quand une cheville avance, l'autre recule presque d'autant. Interprétation dans le **repère aligné sur la première posture**, centré sur le barycentre du corps (donc relativement au corps, pas à la pièce).

**Q7.** Scores sur l'axe 1 : A = −√5, B = 0, D = +√5 ; variance (5 + 0 + 5)/2 = **5 = λ₁**. Sur l'axe 2 tous les scores sont nuls : les trois points sont alignés sur la droite de direction (2, 1), donc aucune dispersion perpendiculaire (λ₂ = 0).

**Q8.** Parts : PC1 **94,2 %**, PC2 4,1 %, PC3 1,4 %. Cumul : 94,2 → **98,3 %** → **99,7 %**. Il faut **2 axes pour 95 %** et **3 axes pour 99 %**. Au moins dix valeurs propres sont nulles : C a 21 lignes de somme nulle (chaque colonne est centrée), donc son rang est au plus 20, et S (30 × 30) a au moins 30 − 20 = **10 valeurs propres nulles**. (Les contraintes de l'alignement — barycentre nul de chaque posture — en ajoutent d'autres : numériquement seules ~9 valeurs dépassent 0,1 mm².)

**Q9.** Le score PC1 est minimal à **1,85 s** (−185 mm) ; il décroît régulièrement de +183 (1,00 s) à −185 : PC1 décrit l'échange des deux jambes. Poids sur les x des chevilles : gauche **−0,471**, droite **+0,511**. Une hausse de 100 mm du score PC1 recule donc la cheville gauche de ~47 mm et avance la droite de ~51 mm en x — ce que montrent les trois dessins µ − √λ₁v₁, µ, µ + √λ₁v₁ (√λ₁ = 146 mm) : les chevilles se croisent.

**Q10.** Erreur moyenne de reconstruction :

| Instant | PC1 (mm) | PC1 et PC2 (mm) | Gain (mm) |
|---|---|---|---|
| 1,50 s | 10,38 | 2,55 | 7,83 |
| 1,75 s | 7,24 | 7,24 | 0,01 |

Avec 1 axe l'erreur va de 2,5 à 18,6 mm, avec 2 axes de 2,0 à 12,4 mm. Le second axe apporte le plus grand gain à **1,00 s (12,8 mm)**. Une part de variance de 98 % est une moyenne sur toutes les coordonnées et tous les instants, dominée par les grands mouvements des chevilles ; elle peut coexister avec des erreurs de 1 cm à certains instants (début et fin, 2,00 s : 12,4 mm), là où la posture s'écarte du plan des deux premiers axes (petits mouvements des bras, du tronc, ou une partie du cycle peu représentée).

**Q11.**

| Tableau | Variance totale (mm²) | Part de PC1 |
|---|---|---|
| P brut | 70 675 | 91,9 % |
| B centré | 36 207 | 91,3 % |
| A aligné | 22 631 | **94,2 %** |

Le centrage enlève la progression dans la pièce, l'alignement enlève la rotation du corps : la variance totale diminue de 68 %. La part de PC1 augmente parce qu'elle est un **rapport** : ce qui est retiré (translation, rotation) est de la variance « parasite » répartie sur d'autres directions, alors que le mouvement des jambes, conservé, domine encore plus ce qui reste.

## Synthèse (les quatre questions initiales)

1. **Marqueurs qui bougent le plus** une fois alignés : les **chevilles** (droite 6368, gauche 5763 mm²), qui font 54 % de la dispersion ; puis genou gauche et coudes. Le bassin bouge le moins (RASI 141 mm²).
2. **Une cheville avance, l'autre recule** : r = −0,991 sur les x, dans le repère du corps.
3. **Deux ou trois nombres suffisent** : 2 scores gardent 98,3 % de la variance, 3 scores 99,7 %. PC1 seul (94 %) est l'alternance des jambes.
4. **Erreur avec deux nombres** : 2,0 à 12,4 mm selon l'instant (moyenne ~5 mm) ; elle n'est pas uniforme, plus forte en fin de seconde.

Limites : une seule seconde de marche (≈ un pas) d'un seul sujet, post-AVC ; 21 postures pour 30 variables, d'où au plus 20 axes non nuls.

## Figures

![Alignement](fig1_alignement.png)
![Dispersion](fig2_dispersion.png)
![Variance](fig3_variance.png)
![Scores](fig4_scores.png)
![Mode PC1](fig5_mode_pc1.png)
![Erreur](fig6_erreur.png)
