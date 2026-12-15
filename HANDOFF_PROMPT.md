# Reproduction prompt: DPA_MED gait dataset preparation

Paste everything below the line into a session opened in a folder that holds the same data. It rebuilds the same code and outputs step by step, and gives the expected results so you can check each step.

---

Reproduce the following data-preparation work exactly, in order. After each step, compare your results with the **Expect** lines and say where they differ. Don't download anything or install packages without asking me.

## Context

The folder contains:
- `s41597-023-02767-y.pdf`: Van Criekinge et al., *Scientific Data* 10:852 (2023). It describes a full-body gait dataset: Vicon motion capture with the Plug-in Gait model, 4 force plates and 14-muscle surface EMG. There are 138 able-bodied adults aged 21–86 and 50 stroke survivors, walking barefoot at their own pace.
- `138_HealthyPiG_10.05/SUBJxx/`: C3D files. `SUBJn (0).c3d` is the standing calibration trial and the others are walking trials.
- `50_StrokePiG/TVCxx/`: walking trials `BWA*.c3d`, a static trial `TVC-n Cal NN.c3d`, and Vicon `.vsk` and `.mp` subject files. TVC47 is the exception: its files are `BWA (0..4).c3d` and the static trial is `(0)`. `TVC47.zip` duplicates that folder.
- `50_StrokePiG/SubjectChar.xlsx`: stroke body measurements.

Environment: Windows, Python 3.14, and pip can't reach a package index. Use only numpy, pandas, matplotlib, openpyxl and pymupdf. When printing Unicode, set `PYTHONIOENCODING=utf-8`. Put all code in a package `gaitkit/` and all outputs in `inventory/`.

## Step 1: Read the paper and survey the files
- Extract the PDF text with `pymupdf`. Note the facts used later:
  - markers at 100 Hz, analog at 1000 Hz;
  - EMG muscles RERS/LERS, RRF/LRF, RVL/LVL, RBF/LBF, RST/LST, RTA/LTA, RGAS/LGAS;
  - subjects the paper lists without EMG: SUBJ23, 48, 54, 72, 85 and SUBJ118–138, plus TVC11, 55, 57;
  - TVC42 and TVC56 have only 2 walking trials;
  - the processing settings: 10 Hz Butterworth filter, EMG band-pass at 10–300 Hz, 50 ms moving average, strides resampled to 1000 points;
  - the processed MAT files and supplementary tables are on Figshare, not here.
- Count the files, and read `SubjectChar.xlsx` raw.
- **Expect:**
  - 789 C3D files, about 1.3 GB;
  - 138 healthy folders and 50 stroke folders;
  - no processed MAT files and no code;
  - TVC56 is absent;
  - the xlsx shows values such as `246189` and `'396,87'`.

## Step 2: C3D reader (`gaitkit/c3dio.py`), numpy only
Write `read_c3d(path, load_data=True)`. It returns an object holding `point_rate`, `analog_rate`, `first_frame`, `last_frame`, `point_labels`, `analog_labels`, `points (frames, n, 4)`, `analog (samples, n)` and `params[GROUP][NAME]`. It has helper methods `marker(label)` and `events()`.
- **Header:** the parameter-section block number is in byte 0. The processor type is in byte 4 of the parameter section: 84 is Intel, 85 is DEC, and anything else is rejected. 16-bit words give point count, first frame, last frame, data-start block and samples per frame. A float in words 7–8 gives the scale (negative means float data), and a float in words 11–12 gives the frame rate.
- **Parameters:**
  - Each entry is a signed name length, a signed id (negative for a group) and the name. Then comes an int16 offset to the next entry.
  - Parameter entries also have a type (-1 char, 1 byte, 2 int16, 4 float), the number of dimensions and the dimensions.
  - Char arrays are split into strings of length dims[0].
  - Merge `LABELS`, `LABELS2`, `LABELS3`… in order.
- **DEC floats:** swap the two 16-bit words and divide by 4.
- **Settings from the parameters:** `POINT:USED/DATA_START/SCALE/RATE/FRAMES` and `ANALOG:USED/RATE` override the header. Samples per frame = round(analog rate / point rate).
- **Data:** each frame holds n_points × 4 values (x, y, z, residual), then n_analog × samples-per-frame values. For integer data, multiply xyz by |scale|. Analog values = (raw − OFFSET) × SCALE × GEN_SCALE.
- **Point label prefixes:** when `SUBJECTS:USES_PREFIXES` is set, Vicon writes point labels as `<subject name>:LKneeAngles`. Strip everything up to the first `:`. This affects 35 healthy subjects, and the prefix contains personal data. Missing this step makes those subjects look as if they have no model outputs.
- **`marker()`:** returns xyz, with NaN where the residual is below 0.
- **`events()`:** pairs `EVENT:CONTEXTS`, `EVENT:LABELS` and `EVENT:TIMES`. Time = minutes × 60 + seconds.
- **Expect:** `SUBJ01/SUBJ1 (1).c3d` has 100 Hz / 1000 Hz rates, 337 frames, 191 points and 42 analog channels.
  - The analog labels are `Force.Fx1…Moment.Mz4`, then `Voltage.RERS…Voltage.LGAS`, `15`, `16`, `FootswitchA`, `FootswitchB`.
  - The events are Left/Right Foot Strike and Foot Off.
  - Plug-in Gait outputs such as `LHipAngles` and `LAnklePower` are among the point labels.

## Step 3: Inventory (`gaitkit/inventory.py`)
Run with `python -m gaitkit.inventory . inventory`. It writes `trials.csv`, `subjects.csv` and `inventory_report.md`.
- **IDs and static trials:** subject ID is `SUBJ%03d` or `TVC%02d`. A trial is static if its name ends in `(0)`, or if it's a stroke trial with `cal` in the name.
- **Per walking trial, record:**
  - the 14 key markers (pelvis, heel, toe, ankle, knee, C7, T10): which are missing, and the worst gap %;
  - Plug-in Gait outputs present, and kinetics = L/RHipMoment present;
  - force plates with |Fz| > 100 N;
  - the number of foot-strike and foot-off events on each side.
- **EMG rules:**
  - Clean each analog label: take the text after the last `.` and map `RTIA`/`LTIA` to RTA/LTA.
  - A muscle-named channel is active when 0.005 V < std < 0.8 V. Unconnected sensors read about 1.1 V of noise.
  - `emg_artefact_heavy` lists active channels where less than 50% of the FFT power lies above 20 Hz.
  - `emg_unlabelled_active` counts channels named only by number that pass the std rule and have at least 50% of their power above 20 Hz.
- **Subject summary:** a subject has EMG if, in at least one trial, 10 or more muscles are active. The report compares that with the paper's list of subjects without EMG, and lists subjects with partial or unnamed EMG.
- **Expect:**
  - 0 read errors;
  - healthy: 138 subjects, 589 files, 3–6 walking trials, 106 with EMG, 138 with kinetics (103 if the label prefix isn't stripped);
  - stroke: 50 subjects, 200 files, 43 with EMG, 50 with kinetics, TVC42 with fewer than 3 trials;
  - 10 subjects without EMG that the paper doesn't list: SUBJ012, 021, 043, 074, 081, 084 and TVC42, 51, 53, 54.

## Step 4: Clean the subject table (`gaitkit/subjects.py`)
Run with `python -m gaitkit.subjects . inventory`.
- **Cleaning `SubjectChar.xlsx` with openpyxl:**
  - Keep only the rows of type "Subject Parameter".
  - Numeric cells formatted `#,##0` with |value| ≥ 1000 are divided by 1000. The decimal point had been read as a thousands separator.
  - Text cells: replace `,` with `.` and convert to a number.
- **Reference values:**
  - stroke: parse the subject's `.mp` file (`$Name = value` lines);
  - healthy: take the `PROCESSING` parameters from the first C3D file that has them, walking trials first.
  - Store 0 as NaN, since 0 means Nexus computed the value.
  - A height below 300 was entered in cm: multiply it by 10 and note it.
- **Outputs:**
  - `stroke_subjectchar_clean.csv`;
  - `subjectchar_vs_reference.csv`, listing disagreements greater than 0.5;
  - `subjects_anthropometrics.csv`, which adds BMI and mean leg length.
- **Expect:**
  - 21 disagreements, which are:
    - TVC22, all fields: its xlsx column is an exact copy of TVC21's, and the true values are 83 kg and 1700 mm;
    - TVC48, LAsisTrocanter: 575.712 in the xlsx where the reference says 57.5712;
    - TVC09, TVC39 and TVC53: their ASIS distances are 0 or blank in the reference.
  - Reference sources: 50 from `.mp`, 118 from C3D, and 20 with no measurements (SUBJ100, 118–123, 125–134, 136–138).
  - Heights in cm: SUBJ047 and SUBJ102.
  - Stroke means (SD): 72 (14) kg, 1705 (79) mm, BMI 25 (4), leg length 881 (47) mm. These match the paper's Table 1.
  - Healthy means (SD), n = 118: 74 (16) kg, 1682 (105) mm, BMI 26 (4). The ranges, 48–157 kg and 1420–1920 mm, match the paper.

## Step 5: EMG cut-off check (`gaitkit/emgcheck.py`)
Run with `python -m gaitkit.emgcheck . inventory`.
- **Data:** for every analog channel in every walking trial, skip force-plate and footswitch channels. Record the std, the burst ratio (95th / 50th percentile of a 50 ms rectified moving average) and the share of power above 20 Hz. Save these to `emg_channels.csv`.
- **Plot `emg_std_hist.png`:**
  - left panel: histogram of log std, with muscle-named and number-named channels shown separately and the 0.005 V and 0.8 V lines marked;
  - right panel: std against share of power above 20 Hz.
- **Plot `emg_examples.png`:** raw traces with envelopes for channels near std 0.0015, 0.004, 0.006, 0.01, 0.03, 0.1, 0.3 and 1.1.
- **Plot `emg_lowfreq_cases.png`:** traces and spectra for TVC28 `BWA_3` LST, SUBJ86 `(4)` LBF, SUBJ2 `(2)` RRF and SUBJ2 `(2)` RTA.
- **Expect:**
  - 10,638 channels;
  - three std clusters: about 0.002 V (flat), 0.006–0.4 V (EMG) and about 1.1 V (saturated noise), with both cut-offs falling in the gaps;
  - only 20 of 6,206 muscle-named channels outside the active range;
  - 300 active muscle-named channels with less than 50% of their power above 20 Hz. These are real EMG with heel-strike spikes or saturation, so flag them and keep them.
  - Number-named channels near 0 high-frequency power are non-EMG devices (e.g. `Pin 23`).
  - The "12–13 of 14" muscle counts come from channels named only by number (243 walking trials), not from the cut-off.
  - 85 subjects have at least one artefact-heavy channel.

## Step 6: EMG channel layouts and name recovery (`gaitkit/emglabels.py`)
- **Tally layouts:** count the cleaned analog labels at positions 24–39 across all files.
  - **Expect** 63 different layouts. The most common is the paper's order, with RERS, LERS, RRF, RVL, RST, RBF, RTA, RGAS, LRF, LVL, LST, LBF, LTA, LGAS in positions 24–37.
  - Others use numbers only, shift the EMG block with `Pin NN` channels, or use the names `RBF2`, `LBF1` and `LBF2`.
- **Recovery rules:** propose a muscle name for each number-named channel.
  - Tier 1, `same_subject`: other walking trials of the same subject have the same number of analog channels and all agree on one muscle name at that index.
  - Tier 2, `neighbour`: the nearest subject in the same group (at most 5 numbers away) whose layout has the same channel count, agrees with every muscle name this trial already has, and names this index.
  - Never assign a muscle the trial already has.
  - Treat `RBF1`/`RBF2` as RBF and `LBF1`/`LBF2` as LBF.
  - Flag `looks_like_emg` with the step 3 std rule.
- **Validation:** for each trial with at least 10 named muscles, hide all of its names, re-infer them, and report accuracy by tier.
- **Run:** `python -m gaitkit.emglabels . inventory --validate`, which writes `emg_label_map.csv` and `emg_label_validation.csv`.
  - Compute the layouts once. During validation, re-infer only the trial being tested and pass it the precomputed layouts.
  - Re-inferring every trial for each hidden trial grows with the square of the number of trials. My first version did that and ran for more than 30 minutes; the fixed version takes about 45 seconds.
- **Expect:**
  - proposals: 812 channels in 184 trials. 94 come from the same-subject tier, 55 of which look like EMG. 718 come from the neighbour tier, only 149 of which look like EMG.
  - validation: same-subject tier 5,751 channels, 99.9% correct; neighbour tier 45 channels, 88.9% correct; 326 channels not recovered.
- **Decision:** accept only the same-subject tier, and only where `looks_like_emg` is true.
  - In `inventory.py`, load `inventory/emg_label_map.csv` and replace the cleaned label at each (subject, file, channel index) with the recovered name. Count these in `emg_labels_recovered`.
  - Add the aliases `RBF1`/`RBF2` → RBF and `LBF1`/`LBF2` → LBF.
  - Rerun step 3.
- **Expect:**
  - 55 channels recovered in 14 trials;
  - healthy subjects with EMG: 107 (SUBJ081 recovers);
  - 9 subjects without EMG that the paper doesn't list (SUBJ081 drops out of the step 3 list).

## Step 7: 3D viewer (`gaitkit/viz3d.py`)
- **Stick figure:** draw these marker segments:
  - head: LFHD, RFHD, RBHD, LBHD;
  - trunk: C7, T10, CLAV, STRN, LSHO, RSHO;
  - arms: SHO → ELB → WRA → FIN;
  - pelvis: LASI, RASI, RPSI, LPSI;
  - legs: ASI → THI → KNE → TIB → ANK, plus ANK, HEE and TOE.

  Centre the data on its mean, and draw `CentreOfMass` when present.
- **`to_html(trial)`:** write one self-contained HTML file with the frame data embedded as JSON. Draw on a canvas with plain JavaScript, no libraries:
  - z is up; rotate about z (yaw) and tilt (pitch), with a slight perspective;
  - drag to rotate, scroll to zoom, space to play or pause, arrow keys to step, plus a time slider, speed choice and a centre-of-mass trail;
  - show foot strike and foot off events as they happen;
  - left side blue, right side red.
- **`snapshot(trial, frames, png)`:** draw still frames with matplotlib 3D.
- **Run:** `python -m gaitkit.viz3d "138_HealthyPiG_10.05/SUBJ01/SUBJ1 (1).c3d"` and `python -m gaitkit.viz3d "50_StrokePiG/TVC03/BWA6.c3d"`. **Expect** `viz/SUBJ01_SUBJ1(1).html` and `viz/TVC03_BWA6.html`.

## Step 8: Stride processing pipeline (`gaitkit/pipeline.py`)
Run with `python -m gaitkit.pipeline . processed [--points N]`. It writes `processed/strides.csv` (one row per stride) and `processed/<group>_strides.npz` (one array per variable, shaped strides × points × 3). `load(group)` returns both, with row i of the table matching index i of every array.
- **Low-pass filtering:**
  - Fill gaps of up to 20 frames by linear interpolation. Longer gaps, and gaps at the start or end, stay NaN.
  - Filter each usable run with `butter(2, 10/(fs/2))` and `filtfilt`.
  - Apply this to `Hip/Knee/Ankle/Pelvis/FootProgress/Thorax/SpineAngles`, `Hip/Knee/AnkleMoment`, `Hip/Knee/AnklePower`, `NormalisedGRF`, the foot markers (HEE, TOE, ANK) and `CentreOfMass`.
- **EMG envelope:** remove the mean, `butter(2, [10, 300] Hz, band)` with `filtfilt`, take absolute values, then a 50 ms moving average.
  - Use only channels with 0.005 V < std < 0.8 V.
  - Apply the recovered names from step 6.
  - Muscles: ERS, RF, VL, BF, ST, TA, GAS.
- **Event times:** convert to 0-based frame index = round(t × 100) + 1 − first frame.
- **Strides:**
  - A stride runs from a foot strike to the next foot strike on the same side, with exactly one foot off of that side in between, and lasts 0.6–4.0 s.
  - Resample to N points (default 101) by linear interpolation. A curve is set to NaN if more than 5% is missing or either end is missing.
  - Store each variable for the stride's own side without the L/R prefix (a right stride stores RKneeAngles as `KneeAngles` and RTA as `EMG_TA`).
- **Force plates:**
  - Read Fz from `FORCE_PLATFORM:CHANNEL` (the 3rd channel of each plate) and average it to 100 Hz.
  - Subtract each plate's median as its baseline. One plate is off the walkway with a constant 20–30 N offset.
  - Zero any plate that never exceeds 100 N.
- **Clean strike:** check over the stance (foot strike to foot off).
  - A foot is "on" plate p when any of its HEE, TOE or ANK markers is inside the plate's corners (±20 mm), below its own 5th-percentile height + 30 mm, and moving slower than 500 mm/s horizontally.
  - The stance foot must be on at least one plate while it's loaded (Fz > 20 N).
  - The other foot must never be on any of those plates while they're loaded.
  - At strike + 2 frames and at foot off − 3 frames, the stance heel or toe must be on a loaded plate.
  - Kinetic curves are NaN for strides that aren't clean.
  - The speed test is essential. Without it, the swinging foot passing low over the plate counts as contact, and only about 0.2 clean strides per side survive.
- **Per stride, record:** stride time; stance %; stride length (heel displacement); speed; cadence (120 / stride time); `clean_kinetics`; `assisted` (TVC48, 51, 54); `has_kinematics`; and the number of EMG muscles.
- **Centre of mass:** express it relative to the stride start, and flip x and y so +x is the walking direction.
- **EMG normalisation:** after collecting all strides, add `EMG_<m>_norm` = envelope ÷ that subject's maximum on that side.
- **Expect:**
  - healthy: 1,688 strides from 138 subjects; stroke: 825 from 50;
  - kinematic strides per side: healthy 6.1, stroke 8.25 (paper: 8);
  - clean kinetic strides per side: healthy 2.5 (paper: about 2), stroke 1.1 (paper: 1.5);
  - subjects with any clean stride: 138 healthy and 33 stroke;
  - speed: healthy 1.22 ± 0.17 m/s, stroke 0.50 ± 0.30 m/s; stance: 61% and 71%;
  - mean curves (`processed/mean_curves.png`):
    - healthy knee flexion peaks at 57° at 71%, ankle power at 2.6 W/kg, vertical force shows a double hump;
    - stroke knee flexion peaks at 42°, ankle power at 0.6 W/kg.

## Step 9: Subject explorer (`gaitkit/explorer.py`)
Run with `python -m gaitkit.explorer . viz/explorer` (add `--page-only` to rewrite only the page).
- **Trial files:** for every walking trial, write `viz/explorer/data/<key>.js`, which assigns the step 7 payload to `window.TRIALS[key]`.
  - Use every 2nd frame (50 Hz), with values rounded to whole mm.
  - Loading a trial means adding a `<script>` tag, which works from `file://` without a server.
- **`index.html`:**
  - Embed a subject index sorted by group and number. For each subject include: height and mass (step 4); median speed, cadence and stance per side (step 8); whether they have EMG (step 3); and the assisted flag.
  - Two panels, each with group, subject and trial dropdowns, previous/next buttons and a facts line.
  - Shared play, scrub and speed controls, and shared rotation.
  - "Follow walker": the camera follows the centre of mass horizontally, and the floor sits at the 1st percentile of marker heights.
  - "Align by stride": each panel maps the shared clock onto its own right foot strikes, so every subject's stride takes 1.1 s on screen.
  - "List subjects by" number or by walking speed.
- **Expect:**
  - 601 trial files, about 57 MB in total;
  - sorting by speed puts SUBJ005 (0.81 m/s) first among healthy subjects and TVC05 (0.11 m/s) first among stroke survivors.

## Step 10: Notebook
Build `gait_dataset_overview.ipynb` with nbformat and run it with nbclient, from the project folder. It loads the saved outputs from `inventory/` instead of rescanning every file. Its first code cell lists the commands that regenerate those outputs. Sections:
1. setup;
2. reading a C3D file: rates, shapes, labels, events, and a plot of right knee angle with plate 1 vertical force and foot strikes marked;
3. 3D snapshots and links to the HTML viewers;
4. the inventory report and a per-group summary;
5. subject table disagreements and anthropometrics compared with Table 1;
6. the EMG cut-off figures;
7. name recovery validation and the accept/reject decision;
8. the stride pipeline: stride counts compared with the paper, spatiotemporal means, the mean-curve figure, and how to `load()` the data;
9. the subject explorer and how to open it;
10. summary and next steps.

**Expect** no errors when it runs.

## Rules
- Some C3D `SUBJECTS:NAMES` values look like recording date + birth date + sex. Don't extract, print or publish them.
- Don't change the raw data files.
