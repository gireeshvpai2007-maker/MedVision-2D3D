# MedVision user guide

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
