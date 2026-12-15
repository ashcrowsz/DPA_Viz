# Gait dataset toolkit and subject explorer

Python tools, analysis outputs and an interactive 3D explorer for the open gait dataset of **Van Criekinge et al. (2023)**: *A full-body motion capture gait dataset of 138 able-bodied adults across the life span and 50 stroke survivors*, Scientific Data 10:852. https://doi.org/10.1038/s41597-023-02767-y

## What is here

| Path | Contents |
|---|---|
| `gaitkit/` | A C3D reader that needs only numpy, plus the dataset inventory, subject-table cleaning, EMG checks, EMG channel-name recovery, stride processing pipeline, 3D viewer and explorer builder. See `gaitkit/README.md`. |
| `viz/explorer/` | **Gait explorer website**. *Compare*: any two subjects walking side by side in 3D, each with a plain-language reading, 14 metrics against the healthy range, and gait curves on a healthy band whose cursor follows the animation. *Population*: a scatter of every subject on any two metrics (click to load), with group stats and correlations. *Guide*: the data, the gait cycle, each measure, and the limits. |
| `viz/*.html`, `viz/*.png` | Single-trial 3D viewers and snapshots. |
| `inventory/` | Inventory tables, the cleaned subject table, EMG checks and figures. |
| `gait_dataset_overview.ipynb` | A walkthrough of everything, with outputs. |
| `APPROACH_AND_FINDINGS.md` | What was done, what the data showed, and what it can be used for. |
| `HANDOFF_PROMPT.md` | A step-by-step prompt to reproduce the work, with expected results. |

The raw C3D files and processed stride arrays aren't in this repository. To rebuild everything:
1. Download the C3D collections from Figshare (https://doi.org/10.6084/m9.figshare.c.6503791.v1) into `138_HealthyPiG_10.05/` and `50_StrokePiG/`.
2. Run:

```
python -m gaitkit.inventory . inventory
python -m gaitkit.subjects . inventory
python -m gaitkit.emgcheck . inventory
python -m gaitkit.emglabels . inventory --validate
python -m gaitkit.inventory . inventory
python -m gaitkit.pipeline . processed
python -m gaitkit.explorer . viz/explorer
```

Requirements: Python 3, numpy, pandas, scipy, matplotlib and openpyxl.

## Hosting the explorer on Cloudflare Workers
`wrangler.jsonc` deploys `viz/explorer/` as static assets, so the default deploy command `npx wrangler deploy` works with no build step. The `name` in that file must match the Worker's name in the Cloudflare dashboard.

## Hosting the explorer on Cloudflare Pages (alternative)
`viz/explorer/` is a ready-built static site: no build step and no server code.
1. In Cloudflare, go to **Workers & Pages → Create → Pages → Connect to Git** and choose this repository.
2. Set **Framework preset** to *None*, leave **Build command** empty, and set **Build output directory** to `viz/explorer`.
3. Deploy. The site has 602 files (about 58 MB) and the largest is under 1 MB, which is well within Pages limits.

To try it locally:

```
python -m http.server 8765 --directory viz/explorer
```

Then open http://localhost:8765.

## Data licence and attribution
The motion data shown in the explorer is derived from the dataset above, published on Figshare by Van Criekinge, Saeys, Truijen, Vereeck, Sloot and Hallemans (2023). Cite the paper and the Figshare collection when using it, and check the licence shown on the Figshare page before redistributing.

The derived files contain marker trajectories and body measurements keyed by study ID only. Subject names stored inside the original C3D files are stripped and never written out.
