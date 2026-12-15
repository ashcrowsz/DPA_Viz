# Approach and findings: DPA_MED gait dataset

## 1. What this project is
The folder holds the raw recordings behind Van Criekinge et al., *A full-body motion capture gait dataset of 138 able-bodied adults across the life span and 50 stroke survivors* (*Scientific Data* 10:852, 2023). Each person walked barefoot at their own pace over a 12 m walkway. Three kinds of data were recorded:
- **Motion:** a Vicon camera system tracked reflective markers at 100 Hz. Vicon's Plug-in Gait model turns the markers into joint angles, forces, moments and powers.
- **Ground reaction forces:** 4 floor-embedded force plates, at 1000 Hz.
- **Muscle activity:** surface EMG at 1000 Hz from 14 muscles: erector spinae, rectus femoris, vastus lateralis, biceps femoris, semitendinosus, tibialis anterior and gastrocnemius, on both sides.

Only the raw C3D files are here. The paper's processed files are on Figshare: stride-normalized MAT/Excel files, figures, example code, and supplementary tables with age, sex, clinical scores and walking speed. Everything below was built from the raw files alone.

## 2. Approach
The goal was to understand exactly what's in the data before analysing anything. That meant checking it against the paper, and fixing or flagging problems rather than taking them on trust. The work went in this order:

1. **Read the paper** for the study design, recording settings, processing settings and the known gaps it lists.
2. **Make the files readable.** No C3D library could be installed (no package index was reachable), so I wrote a small numpy-only C3D reader. It reads markers, model outputs, analog channels, events and all stored parameters.
3. **Take an inventory of every file:** what each trial contains, what's missing, and how that compares with the paper.
4. **Clean the subject table.** The supplied spreadsheet of body measurements was corrupted. I rebuilt it from Vicon's own subject files and checked it against the paper's Table 1.
5. **Check the EMG cut-off against plots.** The rule for "this channel has muscle signal" was a guess at first, so I plotted all 10,638 channels to confirm or correct it.
6. **Recover muscle names for EMG channels named only by number,** and test that with a leave-one-out check.
7. **Add a 3D viewer** for walking trials, and **a notebook** that walks through all of the above.
8. **Build the stride processing pipeline** to the paper's settings, and check it against the paper's stride counts and normal gait patterns.
9. **Build a subject explorer** for comparing how any two subjects walk, side by side.

All code is in `gaitkit/` and all outputs are in `inventory/`. `HANDOFF_PROMPT.md` lists each step with its exact rules, commands and expected results, so the work can be reproduced.

## 3. What I did and what it showed

### 3.1 Files and trials
- All 789 C3D files read. Each subject has one standing calibration trial and 2–6 walking trials. Healthy subjects have 589 files and stroke subjects 200.
- The folder matches the paper except for two points. The paper mentions TVC56, which isn't here. TVC47 uses different file names from the rest of the stroke group, and `TVC47.zip` duplicates its folder.
- Every subject has at least one trial with a loaded force plate, and Plug-in Gait kinetics are present for all 138 healthy and all 50 stroke subjects.
- An early count said 103 healthy subjects had kinetics. That was wrong: in 35 healthy subjects every marker name starts with the subject's name ("…:LKneeAngles"), so the names didn't match. The reader now strips this prefix.

**Interpretation:** the motion data is complete and consistent. The limit is clean force-plate strikes, which are rare (see 3.5). Stride-level kinetic analyses will have far fewer strides than kinematic ones.

### 3.2 The subject table
`SubjectChar.xlsx` had four kinds of error:
- **Decimal points read as thousands separators:** 246.189 mm was stored as 246189.
- **Decimal commas stored as text:** for example `'66,9'`.
- **A copied column:** TVC22's column is an exact copy of TVC21's. TVC22 is really 83 kg and 1700 mm, not 72 kg and 1730 mm.
- **One value off by 10:** TVC48's ASIS–trochanter distance is 575.712 where it should be 57.5712.

I didn't patch the spreadsheet by hand. Instead I took values from the files Vicon itself used: each stroke subject's `.mp` file, and the parameters stored in each healthy subject's C3D files. I then compared the cleaned spreadsheet with those values. Along the way, two healthy heights turned out to be entered in cm (SUBJ047, SUBJ102), and 20 healthy subjects have no measurements anywhere in the local files.

**Result:** the rebuilt table matches the paper's Table 1. Stroke: 72 (14) kg, 1705 mm, leg length 881 mm. Healthy: 74 (16) kg, 1682 mm, with the same ranges as the paper.

**Interpretation:** the spreadsheet shouldn't be used as it is. Any analysis that scales by body mass or leg length should use `inventory/subjects_anthropometrics.csv`. Age and sex aren't in the local files, so age-related questions need the Figshare supplementary tables.

### 3.3 Muscle activity (EMG)
This is where the data is messiest.
- **Different from the paper:** the paper lists 29 subjects without EMG. Ten more lack usable EMG here: SUBJ012, 021, 043, 074, 081, 084 and TVC42, 51, 53, 54. The causes are channels named only by number, partly wired subjects, or no signal at all.
- **Three clear amplitude clusters** (plot: `inventory/emg_std_hist.png`):
  - about 0.002 V: flat, switched-off channels;
  - 0.006–0.4 V: real muscle signal;
  - about 1.1 V: saturated noise from unconnected sensors.

  The cut-off (active between 0.005 V and 0.8 V) falls in the empty gaps, and only 20 of 6,206 muscle-named channels fall outside it. The rule holds.
- **Movement artefact:** about 300 active channels carry most of their power below 20 Hz. The traces (`inventory/emg_lowfreq_cases.png`) show these are real EMG with spikes at heel strike, or a sensor that briefly saturated. A 10–300 Hz band-pass filter, which is what the paper used, removes most of this. These channels are flagged, not dropped. 85 subjects have at least one.
- **Naming is inconsistent:** there are 63 different channel layouts. The paper's order is the most common, but 111 files use only numbers, some shift the EMG block behind other devices (`Pin NN` channels), and some use names like `RBF2` and `LBF1`. This is why many subjects show "12–13 of 14 muscles": one channel had no muscle name in that trial (243 walking trials). The muscles were recorded; the labels are what's missing.
- **Name recovery:** some channels are named only by a number (`7`), so the file doesn't say which muscle the electrode was on. "Inferring" the name means borrowing it from another recording where the same electrode slot *does* carry a muscle name.

  **Why that can work.** On the recording system, an electrode stays plugged into the same slot for the whole session. If a subject's trial 2 names analog channel 30 `RTA`, and trial 3 has the same channel layout but channel 30 is just `7`, then channel 30 in trial 3 is almost certainly still RTA: the hardware didn't change, only the label was lost.

  **The rules, in order of trust:**
  1. *Same subject:* look at the subject's other walking trials that have the same number of analog channels. If they name that slot, and all of them give the **same** name, use it. If they disagree, give up on that channel.
  2. *Neighbouring subject:* subjects with nearby numbers were usually recorded around the same time with the same setup. Find the closest subject (at most 5 numbers away) whose layout matches this trial at every slot this trial does name. Then borrow that subject's name for the unnamed slot.

  Two safety rules apply to both tiers. A name the trial already uses is never assigned twice. A recovered name is only used if that channel's signal also passes the EMG amplitude check from section 3.3.

  **How I tested it.** I took trials where all the names are known and hid them. I then ran the same rules to see whether the right names came back, one trial at a time ("leave-one-out"). Because the true answer was known each time, this measures accuracy directly.

  **Results:**
  - *Same subject:* 5,751 channels tested, **99.9 % correct**. Accepted.
  - *Neighbouring subject:* only 45 channels could be tested, at 88.9 % correct, and most of its proposals don't look like EMG at all. **Rejected.** That's too few tests and too many wrong answers to trust for muscle-level analysis.

  **Effect:** 55 channels in 14 trials got their names back, and SUBJ081's EMG became usable (healthy subjects with EMG went from 106 to 107). The gain is small because most unnamed channels have no named copy in the same subject's other trials, so their names can't be recovered from the local files. The paper's Figshare MAT files may hold the authors' own mapping.

**Interpretation:** EMG is usable for 107 healthy and 43 stroke subjects. Before any amplitude-based analysis, band-pass filter the signal and look at the flagged channels. Unnamed channels must not be assigned by position alone, because the layouts vary too much.

### 3.4 3D visualisation
`gaitkit/viz3d.py` draws a stick figure from the markers: left side in blue, right side in red, and the centre of mass as a yellow point with its path traced. It offers two views:
- `viz3d.to_html(trial)` writes a single HTML file you can rotate, zoom, play and step through, with foot strike and foot off events shown as they happen. It needs no libraries, works offline and can be shared. Examples: `viz/SUBJ01_SUBJ1(1).html` (healthy) and `viz/TVC03_BWA6.html` (stroke).
- `viz3d.snapshot(trial, frames, png)` draws still frames for reports.

It's mainly useful for checking data quality: missing markers, swapped labels, odd events. It's also a quick way to see what stroke gait looks like next to healthy gait.

### 3.5 Stride processing pipeline
`gaitkit/pipeline.py` turns each walking trial into strides, following the paper's Methods. Run it with `python -m gaitkit.pipeline . processed`, and read the results with `gaitkit.pipeline.load(group)`.

**What it does:**
1. **Filtering:** joint angles, kinetics, markers and centre of mass get a 10 Hz low-pass Butterworth filter, 2nd order, run forwards and backwards. That gives zero lag and an effective 4th order. Gaps of up to 20 frames are filled first; longer gaps stay missing.
2. **EMG:** band-pass at 10–300 Hz, rectified, then a 50 ms moving average for the envelope. Envelopes are normalised to each subject's maximum per muscle.
3. **Strides:** a stride runs from one foot strike to the next on the same side, using the events in the C3D, with exactly one foot off in between. Each is resampled to 101 points. The paper used 1000, but at 100 Hz a stride is only about 110 frames, so 1000 just adds interpolation (`--points 1000` reproduces it).
4. **Kinetics:** kept only for clean strikes, where the stance foot alone stands on one or two loaded plates for the whole stance. The authors checked strikes by eye; this check is automatic.
   - A foot counts as on a plate when a heel, toe or ankle marker is inside the plate outline, within 30 mm of floor height, and moving slower than 0.5 m/s.
   - The speed rule matters: without it, a swinging foot passing 1–2 cm over a plate counted as touching it, and almost every healthy stride failed.
   - One plate sits off the walkway and reads a constant 20–30 N. Each plate's baseline (its median) is subtracted, and plates that never carry 100 N are ignored.
5. **Spatiotemporal measures:** stride time, stance %, stride length (heel travel), speed and cadence for every stride.

**Checked against the paper:**

| | Kinematic strides per side | Clean kinetic strides per side | Speed (m/s) | Stance % |
|---|---|---|---|---|
| Healthy, 138 subjects, 1,688 strides | 6.1 | 2.5 (paper: about 2) | 1.22 ± 0.17 | 61 |
| Stroke, 50 subjects, 825 strides | 8.25 (paper: 8) | 1.1 (paper: 1.5) | 0.50 ± 0.30 | 71 |

**Mean curves** (`processed/mean_curves.png`):
- **Healthy:** the patterns are textbook. Knee flexion peaks at 57° at 71% of the stride. Vertical force shows its double hump. Ankle push-off power is about 2.6 W/kg. Tibialis anterior is active at heel strike and in swing, and gastrocnemius in late stance.
- **Stroke:** the knee is stiff (peak 42°), push-off is weak (about 0.6 W/kg), the force curve is flattened, and muscle activity is more continuous. These are classic hemiplegic patterns.

**Interpretation:** the pipeline reproduces the paper's stride counts and normal gait patterns, so its output is ready for analysis. Two cautions:
- Stroke strides mix affected and unaffected legs until the affected side is known (Figshare).
- Stroke kinetics come from only 33 subjects, and the authors didn't quality-check them.

### 3.6 Subject explorer
`python -m gaitkit.explorer . viz/explorer` builds `viz/explorer/index.html`, a page for comparing how different people walk:
- **Two panels side by side:** pick the group (healthy or stroke), subject and trial in each. Step through subjects with arrows, and list them by number or by walking speed.
- **Facts per subject:** height, mass, speed, cadence, stance % per side, and flags for missing EMG or walking with a therapist's hand.
- **Align by stride:** plays one stride of each subject in the same screen time, so a 0.1 m/s stroke walker and a 1.4 m/s healthy walker can be compared phase by phase.
- **Camera:** rotation is shared between the panels, and the camera follows each walker.
- **Data:** each trial loads only when it's picked (601 trials, 57 MB in total). Open the page in a browser, or serve the folder with `python -m http.server 8765 --directory viz/explorer`.

### 3.7 A privacy point
Some C3D files name the subject with what looks like the recording date, the birth date and the sex. I didn't extract or print any of it. Keep it out of anything shared.

## 4. What we can do with it

### Short term (data readiness)
1. **Get the Figshare files:**
   - the processed MAT files, to check the pipeline against the authors' output;
   - Supplementary Tables 1–5, for age, sex, stroke type, **which side the stroke affected**, clinical scores (Functional Ambulation Category, Trunk Impairment Scale, Tinetti) and walking speed. The affected side is needed before stroke strides can be split into affected and unaffected legs.
The notebook `gait_dataset_overview.ipynb` walks through everything above, with figures and outputs already run.

### Research questions the data supports
- **Ageing:** how walking changes across 21–86 years, and especially after 70, where few datasets reach. The data covers joint ranges of motion, push-off power, muscle activation timing and balance margins.
- **Stroke compared with matched controls:** each stroke survivor paired with healthy adults of similar age and sex. Look at which joints and muscles deviate, and on which side.
- **Paretic against non-paretic side:** asymmetry in stride timing, joint angles and muscle activation within each stroke survivor.
- **Links to clinical scores:** whether gait measures track the Functional Ambulation Category, Trunk Impairment Scale and Tinetti scores. This could become a model that predicts walking ability.
- **Trunk and upper body:** this is a full-body dataset, which is uncommon. Trunk control after stroke is one example; the authors have already published on it.
- **Classification or machine learning:** telling stroke gait from healthy gait, or estimating age from gait. 188 subjects is enough for simple models with careful cross-validation.

### Limits to keep in mind
- Everyone walked at their own speed, and speed changes almost every gait measure. Control for speed (as a covariate or by matching) in every comparison. The paper itself says the dataset can't be used for speed analysis.
- Kinetics for the stroke group weren't quality-checked by the authors, and clean force-plate strikes average 1.5 per side.
- Three stroke survivors (TVC48, 51, 54) held a physiotherapist's hand while walking. Exclude them or analyse them separately.
- Stroke survivors were recorded within 5 months of their stroke. The results describe early recovery, not long-term stroke gait.
