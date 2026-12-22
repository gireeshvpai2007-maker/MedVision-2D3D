# Local research registry

Use synthetic data only. This prototype has no authentication, access controls,
audit log or database encryption. Keep it on localhost. Never commit recordings,
databases or participant identifiers. Keep any identity mapping separately
under the research team's approved procedures.

From the repository root in an activated Python environment on Windows:

```cmd
python -m pip install -r backend\requirements-api.txt
python -m unittest discover -s tests -p test_registry.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs and expand Research registry.

1. Run POST /patients once per new participant. Retain the returned patient_id.
   Repeating the request creates another ID. The app cannot detect duplicate people.
2. Run POST /patients/{patient_id}/sessions for each visit with a JSON body
   such as `{"knee":"left"}`. Allowed values are left, right and both.
3. Use GET /patients/{patient_id} to check all visits and file presence.
   Presence alone does not validate content, camera orientation or model accuracy.

The default root is %USERPROFILE%\.medvision on Windows. Set MEDVISION_DATA_DIR
to an absolute private directory outside the repository before starting the API
to override it. SQLite stores IDs, creation times (UTC) and knee selection in
registry.sqlite3. Recordings and results stay on disk under sessions/<session_id>.
Use front.mp4, rear.mp4, left.mp4, right.mp4 and aligned.jsonl. Do not infer
the view from camera numbering. The API does not copy files or run inference.

## Optional camera integration

The camera tool lives on feature/anterior-landmark-pilot. From the repository
root, create a separate working directory once if you need both branches:

```cmd
git fetch origin
git worktree add --detach ..\MedVision-camera origin/feature/anterior-landmark-pilot
python -m pip install av
set "SESSION=%USERPROFILE%\.medvision\sessions\REPLACE_WITH_SESSION_ID"
python ..\MedVision-camera\tools\multiview_video.py "%SESSION%\front.mp4" "%SESSION%\rear.mp4" "%SESSION%\left.mp4" "%SESSION%\right.mp4" --output "%SESSION%\aligned.jsonl"
```

This example performs timestamp alignment only and assumes simultaneous starts.
Use measured offsets for asynchronous recordings. The tool refuses to overwrite
an existing output. Use a fresh session for an independent recording.
