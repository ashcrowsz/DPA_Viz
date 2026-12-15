# gaitkit

Tools for the Van Criekinge et al. (2023) gait dataset (C3D source files).

- `c3dio.py`: a C3D reader that needs only numpy. It reads markers, Plug-in Gait model outputs, analog channels (force plates and EMG), events and all parameters.
- `inventory.py`: scans every C3D file and writes `inventory/trials.csv`, `inventory/subjects.csv` and `inventory/inventory_report.md`.

```
python -m gaitkit.inventory . inventory
```

```python
from gaitkit import read_c3d
c = read_c3d("138_HealthyPiG_10.05/SUBJ01/SUBJ1 (1).c3d")
c.marker("LASI")        # (frames, 3), NaN where the marker is missing
c.points, c.analog      # raw arrays; labels are in c.point_labels and c.analog_labels
c.events()              # foot strike and foot off times in seconds
```

- `subjects.py`: cleans `50_StrokePiG/SubjectChar.xlsx` and builds `inventory/subjects_anthropometrics.csv` for all 188 subjects (`python -m gaitkit.subjects . inventory`).
  - Stroke values come from each subject's Vicon `.mp` file. Healthy values come from the C3D `PROCESSING` parameters.
  - `SubjectChar.xlsx` has these errors:
    - decimal points were read as thousands separators (246.189 became 246189), so those cells are divided by 1000;
    - some values are text with decimal commas;
    - the TVC22 column is a copy of TVC21;
    - TVC48 has LAsisTrocanter 575.712 where it should be 57.5712.
  - Any disagreement with the reference is listed in `inventory/subjectchar_vs_reference.csv`.
  - 20 healthy subjects (SUBJ100, SUBJ118–123, 125–134, 136–138) have no measurements in the local files. Getting them needs the paper's Supplementary Table 2.

- `emglabels.py`: recovers muscle names for channels named only by number, by borrowing the name from the same subject's other trials with the same channel layout (`python -m gaitkit.emglabels . inventory --validate`). Only that tier is used, since it was 99.9% accurate in leave-one-out testing. The neighbour-subject tier was rejected.
- `viz3d.py`: 3D stick-figure viewer. `python -m gaitkit.viz3d TRIAL.c3d` writes a self-contained, interactive HTML file to `viz/`, and `snapshot()` draws still frames.
- `pipeline.py`: stride processing to the paper's settings (`python -m gaitkit.pipeline . processed`). It writes `processed/strides.csv` and `processed/<group>_strides.npz`, and `load(group)` reads them back.
- `explorer.py`: a subject explorer for comparing two subjects side by side in 3D (`python -m gaitkit.explorer . viz/explorer`). Open `viz/explorer/index.html` in a browser.
- `../gait_dataset_overview.ipynb` walks through all of this.

## Notes
- EMG channels are named like `Voltage.RTA`, but some trials use only numbers (`Voltage.7`). The muscle mapping for those trials is not in the file.
- `emgcheck.py` writes `inventory/emg_channels.csv` (one row per channel per walking trial), `emg_std_hist.png` and `emg_examples.png`.
- The cut-offs were checked against those plots. Channel std falls into three separate clusters:
  - about 0.002 V: switched off or flat;
  - 0.006–0.4 V: muscle signal;
  - about 1.1 V: saturated noise from an unconnected sensor.

  A channel counts as active when its std is between 0.005 V and 0.8 V. Only 20 of 6,206 muscle-named channels fall outside that range.
- "12–13 of 14 muscles" usually means one channel is named only by a number in that trial. It is rarely a cut-off problem (243 walking trials are affected).
- `emg_artefact_heavy` lists active channels with less than half their power above 20 Hz. Most are real EMG with heel-strike spikes, and a few are saturation transients. A 10–300 Hz band-pass removes most of it. Check these before using amplitude measures.
- A channel named by a number counts as EMG only if it also has at least half its power above 20 Hz. Some files carry other analog devices (e.g. `Pin 23`) with slow, non-EMG waveforms.

## summaries.py
Per-subject gait metrics (speed, cadence, stride length, stride-time variability, stance per side, joint ranges, peak knee flexion in swing, hip extension, pelvic obliquity, CoM vertical excursion, ankle push-off power, peak vertical GRF), mean curves per side, the healthy reference (mean, SD, 5th/95th percentiles), and rule-based plain-language readings (red when more than 2 SD from the healthy mean, or speed under 0.8 m/s). Used by explorer.py.

## procrustes.py
Similarity Procrustes (Kabsch-Umeyama) alignment of two skeletons in numpy: centroids, centring, cross-covariance H = Y0^T X0, SVD H = U S V^T, rotation R = U D V^T with the reflection fix, scale s = tr(D S)/||X0||^2, translation t = mu_Y - s R mu_X. `python -m gaitkit.procrustes . procrustes` checks a known transform and writes the TVC03-on-SUBJ001 figure. The practical notebook procrustes_practical.ipynb is built by build_procrustes_notebook.py.
