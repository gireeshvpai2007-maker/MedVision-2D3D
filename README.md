# MedVision-2D3D

> **AI-driven multi-view knee landmark detection and 2D-to-3D reconstruction research**

## Already set up with MedVision-registry and MedVision-2D3D?

From either repository root in Windows Command Prompt, run the demo with the existing virtual environment.

```cmd
cd /d "..\MedVision-registry"
"..\MedVision-2D3D\.venv\Scripts\python.exe" -m backend.demo "..\MedVision-2D3D" --with-model
```

For this folder layout use `..\MedVision-2D3D` wherever the following guide uses `..\MedVision-camera`. Activate the existing environment with `call ..\MedVision-2D3D\.venv\Scripts\activate.bat` in the registry folder.

[Fresh setup](#run-medvision-locally) · [Start the API](#start-the-api) · [Manual workflow](#register-a-session) · [Training](#train-a-model) · [Research overview](#research-overview)

## Run MedVision locally

Use **Windows Command Prompt (cmd.exe)** with Git and 64-bit Python 3.12. Start in a folder where `MedVision-run` and `MedVision-camera` do not exist. This keeps any existing checkout untouched. The registry and camera scripts are on separate branches.

```cmd
git clone --branch feature/patient-registry https://github.com/gireeshvpai2007-maker/MedVision-2D3D.git MedVision-run
cd MedVision-run
git worktree add --detach ..\MedVision-camera origin/feature/anterior-landmark-pilot
py -3.12 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r backend\requirements-api.txt av numpy
python -m backend.demo ..\MedVision-camera
```

Look for `PASS: 4 cameras, 5 aligned frames, registry files present`. The example creates a synthetic patient and visit, generates four small MP4s, matches frames by timestamp and checks the saved files through FastAPI.

**Include model inference and evaluation** by running these two additional commands in the same window.

```cmd
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m backend.demo ..\MedVision-camera --with-model
```

The second run trains for one step on artificial dots, applies one checkpoint to four streams and evaluates the front view. These checks establish that the software runs. Landmark accuracy on real recordings remains unverified.

## Pick a workflow

| Goal | Start here |
| --- | --- |
| Demonstrate the pipeline without recordings | [Run MedVision locally](#run-medvision-locally) above |
| Use a checkout you already have | [Existing checkout](#existing-checkout) |
| View the demo in a browser | [Start the API](#start-the-api) |
| Run the manual workflow | [Register a session](#register-a-session) |
| Produce a checkpoint from labeled stills | [Train a model](#train-a-model) |
| Check the code or diagnose an error | [Tests and troubleshooting](#tests-and-troubleshooting) |

**Data boundary.** Use synthetic data with this local prototype. It has no user authentication, audit trail or database encryption. Keep recordings, mappings, checkpoints and labels outside Git. Use approved infrastructure and obtain research authorization before handling participant data.

## Existing checkout

Skip this section after a fresh installation. From your existing repository root, run the following. If `git status --short` lists changes, keep that checkout intact and use the fresh installation above in another folder.

```cmd
git status --short
git remote -v
git fetch origin
git worktree list
```

These commands assume `origin` is the GitHub repository. For a clean checkout, switch to the registry branch. The `checkout.defaultRemote` option uses GitHub when the same branch name is present on multiple remotes.

```cmd
git -c checkout.defaultRemote=origin switch feature/patient-registry
git pull --ff-only origin feature/patient-registry
git worktree add --detach ..\MedVision-camera origin/feature/anterior-landmark-pilot
```

Run the worktree command only once. If that folder is already the camera checkout, keep it and verify that `dir ..\MedVision-camera\tools\multiview_video.py` finds the script. To refresh a clean, detached camera worktree later, fetch in the registry folder and run `git -C ..\MedVision-camera switch --detach origin/feature/anterior-landmark-pilot`.

For an existing Python 3.12 virtual environment, start at the activation line. Otherwise create it with `py -3.12 -m venv .venv`.

```cmd
call .venv\Scripts\activate.bat
python -m pip install -r backend\requirements-api.txt av numpy
python -m backend.demo ..\MedVision-camera
```

Install PyTorch as shown above for model commands. Use an existing compatible PyTorch installation if available.

## Start the API

Run commands from the registry repository root throughout this guide. The demo uses FastAPI's local test client and always writes under `%USERPROFILE%\.medvision-demo`. Every run creates a new patient ID and session ID. Keep the printed URL and folder path.

**Window A** — use the same demo database to inspect those records.

```cmd
call .venv\Scripts\activate.bat
set "MEDVISION_DATA_DIR=%USERPROFILE%\.medvision-demo"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Leave the server running. Open [Swagger UI](http://127.0.0.1:8000/docs) or the patient URL printed by the demo. A successful demo has four camera entries and a results entry with `present` set to `true`. The flag checks file existence only. Press Ctrl+C in Window A to stop the server.

**Window B** — open another Command Prompt in the same registry root. Keep using this window so the variables survive between steps.

```cmd
call .venv\Scripts\activate.bat
set "MEDVISION_DATA_DIR=%USERPROFILE%\.medvision-demo"
set "CAM=..\MedVision-camera\tools"
set "API=http://127.0.0.1:8000"
curl.exe -fsS "%API%/health"
```

Expect `{"status":"healthy","project":"MedVision-2D3D"}`. With no environment override, the API uses `%USERPROFILE%\.medvision` instead. SQLite stores UUIDs, knee selection and timestamps in `registry.sqlite3`. The files live in a separate subfolder for each visit.

## Register a session

For a new synthetic participant, run this in Window B. The commands prompt you to paste just the returned UUIDs without quotes. Save both IDs. For another visit by the same participant, skip the first POST and reuse the existing patient ID. The registry does not detect duplicates.

```cmd
curl.exe -fsS -X POST "%API%/patients"
set /p "PATIENT=Paste patient_id here: "
curl.exe -fsS -X POST "%API%/patients/%PATIENT%/sessions" -H "Content-Type: application/json" -d "{\"knee\":\"left\"}"
set /p "VISIT=Paste session_id here: "
set "SESSION=%MEDVISION_DATA_DIR%\sessions\%VISIT%"
curl.exe -fsS "%API%/patients/%PATIENT%"
dir "%SESSION%"
```

Use `left`, `right` or `both` for the knee. This field describes the visit. The annotation and evaluation examples follow one knee per run. In Swagger UI the same operations are under **Research registry**. Choose **Try it out**, supply the request body `{"knee":"left"}` for a visit and click **Execute**.

## Prepare the four recordings

The API creates the folder. The operator supplies the files and runs the processing scripts. The `/upload-image` endpoint validates single images only.

To rehearse every step, use the **Folder** printed by the **--with-model** demo as the source below. The lighter demo also works through alignment. You can also use a folder with your own four synthetic MP4s. Confirm the view for each camera before naming files. The scripts never assume that camera 01 is front.

```cmd
set /p "SOURCE=Paste the source folder path without quotes: "
copy /-Y "%SOURCE%\front.mp4" "%SESSION%\front.mp4"
copy /-Y "%SOURCE%\rear.mp4" "%SESSION%\rear.mp4"
copy /-Y "%SOURCE%\left.mp4" "%SESSION%\left.mp4"
copy /-Y "%SOURCE%\right.mp4" "%SESSION%\right.mp4"
dir "%SESSION%\*.mp4"
curl.exe -fsS "%API%/patients/%PATIENT%"
```

Use a fresh visit and check all four `present` flags before running the next step. Do not overwrite recordings from a previous visit.

## Align the videos

```cmd
python "%CAM%\multiview_video.py" "%SESSION%\front.mp4" "%SESSION%\rear.mp4" "%SESSION%\left.mp4" "%SESSION%\right.mp4" --offset-ms 0 0 0 --tolerance-ms 20 --output "%SESSION%\aligned.jsonl"
python -c "import json,sys; print(json.loads(next(open(sys.argv[1],encoding='utf-8'))))" "%SESSION%\aligned.jsonl"
curl.exe -fsS "%API%/patients/%PATIENT%"
```

- Each JSON line represents a front frame with a timestamp and four view entries. Check the unmatched counts printed at the end. This command performs alignment only.
- The three offsets are in milliseconds, ordered **rear, left, right** relative to front. Zero assumes simultaneous starts. For example, `--offset-ms 10 -5 0` means the rear started 10 ms later and the left 5 ms earlier. Use measured values.
- Each stream starts at its first presentation timestamp. A match more than 20 ms away becomes `null` at the default tolerance. A slower camera can contribute the same frame more than once.
- The registry recognizes `aligned.jsonl`. The other output files below remain in the same folder. The multiview tool requires a new output name and a filesystem that supports hard links, such as local NTFS.

## Run one checkpoint on four views

The model emits 20 heatmaps. The current video decoder reads anterior IDs **1–12**. Treat rear and side predictions as experimental. This workflow does not perform 3D reconstruction.

For the demo, set `SOURCE` to the folder printed by the **--with-model** run and use its checkpoint and masks with the matching synthetic videos. For a separate experiment, use the appropriate model from [Train a model](#train-a-model) and matching masks. Keep the settings file and masks together under `SOURCE`.

```cmd
set "MODEL=%SOURCE%\debug\debug_model.pt"
type "%SOURCE%\views.json"
python "%CAM%\multiview_video.py" "%SESSION%\front.mp4" "%SESSION%\rear.mp4" "%SESSION%\left.mp4" "%SESSION%\right.mp4" --checkpoint "%MODEL%" --views "%SOURCE%\views.json" --offset-ms 0 0 0 --tolerance-ms 20 --output "%SESSION%\predictions.jsonl"
```

Repeat your measured offsets here. The script loads the checkpoint once and applies it to all four recordings. Read each view's `landmarks` under `views`. Check `experimental_cross_view` before interpreting any results.

Example `views.json` for uncropped videos, saved as UTF-8 without a byte order mark.

```json
{
  "front": {"mask": "front_mask.png"},
  "rear":  {"mask": "rear_mask.png"},
  "left":  {"mask": "left_mask.png"},
  "right": {"mask": "right_mask.png"}
}
```

Add `"roi": [100, 700, 700, 550]` inside an individual view only if that example rectangle fits the video and covers the intended region. The order is X, Y, width, height. Each grayscale PNG must contain only 0 and 255, with white marking allowed pixels. Its size must match the crop or, when uncropped, the full frame. Fixed masks require the knee to stay aligned throughout the recording. A candidate outside the mask becomes `undetected` with a `null` point. The all-white example masks exercise the file format only.

## Label and evaluate the front view

The evaluator needs one prediction object per frame. Use the single-camera command here because the four-camera output nests predictions inside `views`.

```cmd
python "%CAM%\predict_anterior_video.py" "%MODEL%" "%SESSION%\front.mp4" "%SOURCE%\front_mask.png" --output "%SESSION%\front.jsonl"
```

For the artificial dots, use the supplied labels to reproduce the example.

```cmd
python "%CAM%\evaluate_anterior_video.py" "%SESSION%\front.jsonl" "%SOURCE%\labels.json" > "%SESSION%\report.json"
type "%SESSION%\report.json"
```

For manual annotation, choose frame numbers that exist in the clip. Frame numbering starts at zero. The following example uses three of the five demo frames. Close the Tk test window before continuing.

```cmd
python -m tkinter
python "%CAM%\label_anterior_video.py" "%SESSION%\front.mp4" --frames 0 2 4 --output "%SESSION%\manual.json"
python "%CAM%\evaluate_anterior_video.py" "%SESSION%\front.jsonl" "%SESSION%\manual.json" > "%SESSION%\manual_report.json"
type "%SESSION%\manual_report.json"
```

Select a frame and landmark ID, click the visible point, leave uncertain points empty and click **Save labels** before closing. Repeat the same labeling command to resume. For cropped input, append the matching `--roi X Y WIDTH HEIGHT` values to the video predictor and labeler. Labels are stored in full-frame pixels. Include every labeled frame in inference.

Read `overall.matched_points` and `overall.missing_predictions` alongside mean and median pixel error. Only matched points contribute to those errors. The `per_landmark` section helps locate difficult IDs. A missing mean indicates no matches.

## Train a model

**Optional.** The full demo creates a debug checkpoint automatically. To run training yourself with the demo's `SOURCE` and a new `SESSION` from the manual steps, use the following.

```cmd
python "%CAM%\train_landmarks.py" "%SOURCE%\debug.json" --steps 1 --output "%SESSION%\debug"
python "%CAM%\predict_anterior.py" "%SESSION%\debug\debug_model.pt" "%SOURCE%\dots.png" "%SOURCE%\front_mask.png" > "%SESSION%\still.json"
type "%SESSION%\still.json"
```

This writes `debug_model.pt`, `training_predictions.json` and overlays. Increase `--steps` for a longer debugging run and use a fresh output directory. Fitting one image cannot measure performance on unseen participants.

**Participant pilot.** Prepare separate UTF-8 JSON arrays named `train.json`, `validation.json` and optionally `test.json`. Each row needs a unique still image path relative to the manifest, a pseudonymous `subject_id` and exactly 20 coordinate slots in landmark order. In this format, positions belong to the saved image. A video label file with `frame_index` fields must be paired with exported stills and converted before training.

```json
[
  {
    "image": "stills/frame_000.png",
    "subject_id": "demo-001",
    "points": [[8,16],[24,16],[40,16],[56,16],[8,32],[24,32],[40,32],[56,32],[8,48],[24,48],[40,48],[56,48],null,null,null,null,null,null,null,null]
  }
]
```

The sample coordinates are artificial. Supply at least one labeled point per image. Training must cover IDs 1–12 across the set. Leave IDs 13–20 null. Keep every participant within one split, including all their visits. Use this command only when the manifests exist. Omit `--test` and its path if no separate test set is ready.

```cmd
set /p "DATA=Folder containing the pilot manifests: "
python "%CAM%\train_landmarks.py" "%DATA%\train.json" --validation "%DATA%\validation.json" --test "%DATA%\test.json" --steps 500 --output "%SESSION%\pilot"
type "%SESSION%\pilot\metrics.json"
set "MODEL=%SESSION%\pilot\anterior_model.pt"
```

For another inference run, retain this `MODEL` value and select a new JSONL output name. Review `metrics.json`, split predictions and overlays. Red indicates the model prediction and green marks the label.

## Tests and troubleshooting

Run from the registry root with the environment activated.

```cmd
python -m unittest discover -s tests -p test_registry.py -v
python -m unittest discover -s ..\MedVision-camera\tests -p test_multiview_video.py -v
```

Expect two tests per command. The alignment test deliberately introduces gaps. The shared-model unit test uses a simulated predictor. The `--with-model` demo runs actual PyTorch inference on synthetic inputs.

| Symptom | Check |
| --- | --- |
| No module named backend.demo | Run `git branch --show-current` from the registry root and update `feature/patient-registry`. |
| Camera tool missing | Check `git worktree list` and the path passed to the demo. |
| Package unavailable | Check `where python` and `python -m pip --version`. Activate the registry environment in each window. |
| Patient missing or files absent | Confirm the server uses the same `MEDVISION_DATA_DIR` and the visit folder belongs to that patient. |
| Output already exists | Use a fresh output path or visit. Keep earlier results intact. |
| Mask dimensions fail | Compare the PNG size to the exact crop or full video dimensions. |
| Labeling window fails | Verify Tk with `python -m tkinter` on a desktop Python install. |
| Many unmatched frames | Check stream order, timestamps and measured offsets before changing tolerance. |

**Reproducibility.** The camera example was checked against commit `f7490fb` with Python 3.12 on Linux. The commands above use Windows Command Prompt syntax. The examples test file handling, alignment, inference and evaluation using synthetic inputs. They do not establish anatomical correctness, generalization to other views or clinical performance.

---

## Research overview

MedVision-2D3D is an interdisciplinary research project focused on developing a computer-vision pipeline for extracting meaningful 3D information from multiple 2D observations of the knee.

The **current implementation stage** focuses on detecting and tracking standardized knee landmarks from 2D video captured using a four-camera setup. The resulting multi-view landmark data is intended to provide the foundation for later 3D reconstruction, biomechanical analysis, and expert-guided clinical interpretation.

A new systems-engineering direction discussed on **20 August 2026** is a rover-based camera platform designed to support smooth sideways camera movement and maintain useful observation while the subject moves. This is currently a proposed extension and is not yet represented as a completed hardware system.

> ⚠️ **Research status:** The project is under active development. The exact anatomical terminology, dataset characteristics, model architecture, evaluation protocol, rover design, control strategy, and later clinical objectives will be finalized as the dataset and expert/industrial guidance become available.

---

## 🔬 Current Research Objective

The initial CSE/AI task is to identify and track predefined knee landmarks from four camera views:

- **Front**
- **Rear**
- **Left side**
- **Right side**

The current landmark reference contains **20 numbered landmarks**. For the initial implementation, the landmarks are represented by their numerical IDs rather than assumed anatomical names. Anatomical terminology will be assigned after confirmation from the research supervisor / orthopedic expert.

### Initial model output

For each visible landmark in a frame:

```text
Landmark ID → (x, y) + confidence
```

The system will then track these landmark coordinates across consecutive video frames.

---

## 🎯 Research Pipeline

```text
                 FOUR CAMERA 2D VIDEO
                         │
          ┌──────────────┼──────────────┐
          ↓              ↓              ↓
       Front           Rear        Left / Right
          │              │              │
          └──────────────┼──────────────┘
                         ↓
                  Frame Extraction
                         ↓
                Knee Landmark Detection
                         ↓
                 2D Coordinates (x, y)
                         ↓
                   Confidence Scores
                         ↓
                  Temporal Tracking
                         ↓
               Multi-View Correspondence
                         ↓
                  Future 3D Reconstruction
                         ↓
               Biomechanical Analysis
                         ↓
             Expert-Guided Interpretation
```

### New hardware extension

The 20 August 2026 meeting introduced a proposed rover/camera layer around the capture system:

```text
Moving Subject
      ↓
Dynamic Rover-Based Camera Platform
      ↓
Smooth Camera Movement / Subject Following
      ↓
Multi-View Video Capture
      ↓
20-Point Knee Landmark Detection
      ↓
Temporal Tracking
      ↓
Future Multi-View 3D Analysis
```

The rover is currently a **proposed hardware extension**. The immediate AI priority remains reliable landmark detection and temporal tracking.

### Current scope

The present stage is **landmark detection and tracking**. It is not currently intended to directly diagnose ACL injury or classify specific knee conditions.

Clinical interpretation and condition-specific analysis are planned only for later stages after sufficient data and expert-labelled information are available.

---

## 📌 Landmark Standard

The project currently uses the numbered landmark scheme from the approved reference image:

```text
1, 2, 3, ... 20
```

The canonical schema is maintained in:

`config/landmarks.yaml`

Each landmark is represented using image-pixel coordinates with:

- `x` — horizontal coordinate
- `y` — vertical coordinate
- `confidence` — model/annotation confidence where applicable

The coordinate convention currently uses the **top-left image origin**, with `x` increasing to the right and `y` increasing downward.

---

## 📷 Four-Camera Data Design

The intended data organization is:

```text
data/
├── raw/
│   ├── front/
│   ├── rear/
│   ├── left_side/
│   └── right_side/
│
├── processed/
│
└── annotations/
```

The four views provide complementary 2D observations of the subject while walking through the experimental setup.

Patient/clinical video and other restricted research data should **not** be committed to this public repository.

---

## 🤖 Rover / Dynamic Camera Direction

The rover concept is intended to solve a practical capture problem: a moving subject can leave the useful field of view of a fixed camera or produce less useful viewpoints during movement.

### Current concept

- A camera is mounted on a mobile rover/platform.
- The platform is intended to provide controlled sideways movement.
- The camera should move smoothly while maintaining observation of the subject.
- Subject-following and camera-positioning logic can be developed and validated separately from the landmark model.
- The rover will eventually feed the same perception pipeline rather than becoming a separate analysis system.

### Development strategy

The rover should be developed incrementally:

```text
Manual / controlled rover movement
              ↓
Camera-following control logic
              ↓
Subject tracking integration
              ↓
Smooth movement validation
              ↓
Integration with multi-camera capture
```

The physical rover design, motors, control electronics, navigation method, and final tracking algorithm are still under development and should not be treated as finalized specifications.

More detailed planning is documented in:

`docs/rover-camera-system.md`

---

## Run anterior landmark prediction on a video

Use the checkpoint from the image trainer. Install PyAV in the same environment with `python -m pip install av`.

```console
python tools/predict_anterior_video.py path/to/anterior_model.pt path/to/front.mp4 path/to/mask.png --output data/processed/front_landmarks.jsonl
```

The video must show the anterior view. For a video that already contains a knee crop, supply a binary PNG mask with the same dimensions as the video. For a fixed crop within a larger frame, add `--roi X Y WIDTH HEIGHT` and supply a mask sized to that crop. White pixels mark the allowed region. The crop and mask are reused across frames, so the knee must remain aligned with them throughout the clip.

Each JSONL row contains a zero-based `frame_index`, `timestamp_ms` measured from the first decoded frame using the video's presentation timestamps, and predictions for landmark IDs 1–12. Candidate points use full-frame pixel coordinates. Peaks outside the mask have status `undetected` and a null point. Use `--every-n-frames N` to sample frames while preserving their original frame indices and timestamps.

For training, annotate still images or selected video frames using the existing image manifest. Keep all frames from the same participant in the same split. A checkpoint fitted to one reference image can verify the pipeline. Evaluate detection on held-out participants before drawing accuracy conclusions.

### Measure landmark error on a video

Use the local annotation window to click landmarks and save full-frame pixel coordinates. The optional crop changes the display only. Open an existing labels file with the same command to continue editing those labels. Save before closing the window.

```console
python tools/label_anterior_video.py data/raw/front/front.mp4 --frames 0 20 40 --roi 100 700 700 550 --output data/processed/front_labels.json
```

Label selected frames from the same video using zero-based `frame_index` values and full-frame pixel coordinates. The labels file is a JSON array. Each row has `frame_index` and `points`, an array of 20 slots in landmark ID order. Use `[x, y]` for a manually labeled point and `null` for an unavailable label. IDs 13–20 are `null` for the anterior view. For example, this row labels only ID 1 on frame 20.

```json
[
  {"frame_index": 20, "points": [[320, 450], null, null, null, null, null, null, null, null, null, null, null, null, null, null, null, null, null, null, null]}
]
```

```console
python tools/evaluate_anterior_video.py data/processed/front_landmarks.jsonl data/processed/front_labels.json
```

The report includes mean and median pixel error for matched points and counts missing predictions separately, overall and per landmark. Manual labels are required to measure error. Include every labeled frame in the inference output and use a consistent participant and knee within the video.

## 🧠 Development Stages

### Stage 1 — Dataset Understanding 🔄

- Inspect the available dataset
- Verify the four camera views
- Understand image/video characteristics
- Inspect annotation format
- Verify the numbered landmark definitions
- Determine left/right knee representation

### Stage 2 — 2D Landmark Detection ⏳

- Prepare the training data
- Establish a baseline keypoint-detection approach
- Detect the 20 standardized landmarks
- Produce `(x, y)` coordinates and confidence values
- Evaluate localization accuracy

### Stage 3 — Video-Based Temporal Tracking ⏳

- Track landmarks across consecutive frames
- Analyze landmark trajectories
- Evaluate tracking consistency

### Stage 4 — Rover / Dynamic Camera Prototype 🆕

- Define the camera platform movement requirements
- Prototype controlled sideways movement
- Develop subject-following / camera-positioning logic
- Validate smooth camera motion
- Integrate the camera layer with the perception pipeline

### Stage 5 — Multi-View Analysis ⏳

- Associate corresponding landmarks across camera views
- Establish multi-view consistency
- Prepare data for 3D reconstruction

### Stage 6 — 3D Reconstruction ⏳

- Investigate reconstruction methods
- Estimate 3D landmark positions
- Validate reconstruction against appropriate ground truth when available

### Stage 7 — Biomechanical / Clinical Analysis ⏳

- Extract movement-related features
- Investigate normal and abnormal movement patterns
- Incorporate orthopedic expert knowledge and labelled data
- Explore condition-specific interpretation in later research stages

---

## 📂 Repository Structure

```text
MedVision-2D3D/
│
├── config/
│   └── landmarks.yaml              # Canonical 20-landmark schema
│
├── data/
│   ├── raw/                        # Local/restricted camera data
│   │   ├── front/
│   │   ├── rear/
│   │   ├── left_side/
│   │   └── right_side/
│   ├── processed/                  # Processed local datasets
│   └── annotations/                # Annotation documentation/data format
│
├── docs/
│   ├── literature-review.md        # Literature review and research matrix
│   ├── research-problem.md         # Current research problem and scope
│   ├── rover-camera-system.md      # New rover/dynamic-camera direction
│   └── supervisor-meetings.md      # Formal supervisor meeting record
│
├── experiments/
│   └── landmark-detection/         # Controlled landmark-detection experiments
│
├── notebooks/                      # Exploratory research notebooks
│
├── results/
│   ├── figures/                    # Research figures
│   ├── tables/                     # Result tables
│   └── visualizations/             # Prediction/tracking visualizations
│
├── src/
│   ├── preprocessing/              # Data and frame preprocessing
│   ├── models/                     # AI/ML models
│   │   └── knee_landmark/          # Knee landmark detector
│   ├── tracking/                   # Temporal landmark tracking
│   ├── evaluation/                 # Evaluation utilities
│   └── visualization/              # Landmark/tracking visualization
│
├── requirements.txt                # Current Python environment
├── .gitignore
└── README.md
```

---

## 📓 Research Workflow

The repository follows a reproducible research workflow:

```text
Literature Review
      ↓
Research Problem Definition
      ↓
Dataset Inspection
      ↓
Annotation Standardization
      ↓
Baseline Model
      ↓
Experiments
      ↓
Evaluation
      ↓
Tracking
      ↓
Rover / Dynamic Camera Integration
      ↓
Multi-View Analysis
      ↓
3D Reconstruction
```

Research decisions, experiments, assumptions, and results should be documented rather than kept only in code or notebooks.

---

## 🛠️ Planned / Current Technology Stack

The project currently uses Python-based research tooling, with the final ML stack to be selected after dataset inspection and baseline-method analysis.

- Python
- NumPy
- Pandas
- OpenCV
- PyYAML
- Matplotlib
- Jupyter
- Future ML framework/model dependencies as required
- Future rover control / embedded components as the hardware design is finalized

The repository intentionally avoids committing model-specific dependencies until the actual dataset and task constraints have been examined.

---

## 📚 Research Documentation

The main research documentation is maintained in:

- `docs/research-problem.md` — current research question, scope, input/output and future direction
- `docs/literature-review.md` — literature review and research matrix
- `docs/supervisor-meetings.md` — formal supervisor discussions and task clarification
- `docs/rover-camera-system.md` — proposed rover and dynamic-camera direction

Detailed meeting notes should record decisions and implementation direction while avoiding restricted or patent-sensitive information.

---

## 🔐 Data, IP and Research Ethics

This repository is intended for research documentation and reproducible code development.

The following should not be publicly committed without explicit authorization:

- Patient-identifiable information
- Clinical videos/images
- Restricted datasets
- Unpublished sensitive research material
- Patent-sensitive implementation details
- Credentials or private configuration

Kanthi Mam is currently preparing a patent application based on the team's research approach. Until the research team confirms what can be disclosed publicly, patent-sensitive implementation details should remain outside this public repository.

Raw clinical data should remain in the approved storage environment.

---

## 🚧 Current Status

**Research phase:** The registry and video tools run together in a synthetic example using two feature branches. The example covers file handling, time alignment, checkpoint loading and evaluation.

**Current AI focus:** Four-camera 2D knee landmark detection and temporal tracking using the standardized 20-point reference.

**New systems direction:** Prototype a rover-mounted camera platform for controlled sideways movement and smoother subject tracking.

**Next AI milestone:** Confirm view-specific labels and timing with the research team, then measure detection error and missing predictions on independent, approved recordings.

**Next systems milestone:** Define and prototype the rover/camera movement requirements without committing to an unverified hardware architecture.

The model architecture, final evaluation metrics, rover control method, and later 2D-to-3D/clinical methodology will be determined from the available data, literature, and supervisor/orthopedic/industrial expert guidance.

---

## 👥 Research Collaboration

MedVision-2D3D is an interdisciplinary research effort involving **Computer Science and Electronics & Communication Engineering**, with future clinical interpretation informed by orthopedic expertise and project development receiving industrial guidance.

> This repository documents the research process while protecting restricted clinical, unpublished, and patent-sensitive research material.
