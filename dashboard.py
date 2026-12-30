"""Local MedVision research console. Run from the registry checkout."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import UUID

import av
from PIL import ImageDraw
import streamlit as st

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from backend.registry import (database, create_patient, create_session, get_patient,
                              Session, VIEWS)
from backend.demo import make_inputs, process

os.environ.setdefault("MEDVISION_DATA_DIR", str(Path.home() / ".medvision-demo"))
camera = Path(os.environ.get("MEDVISION_CAMERA_DIR", BASE.parent / "MedVision-2D3D"))
if not (camera / "tools/multiview_video.py").exists() and "MEDVISION_CAMERA_DIR" not in os.environ:
    camera = BASE.parent / "MedVision-camera"
tools = camera.resolve() / "tools"


def save_clip(file, dest):
    with TemporaryDirectory(dir=dest.parent) as tmp:
        clip = Path(tmp) / "video.mp4"
        file.seek(0)
        with clip.open("wb") as out:
            shutil.copyfileobj(file, out)
        with av.open(str(clip)) as source:
            if not source.streams.video or next(source.decode(video=0), None) is None:
                raise ValueError("No readable video frames")
        dest.hardlink_to(clip)


def overlay(folder):
    output = folder / "preview.mp4"
    with TemporaryDirectory(dir=folder) as tmp, av.open(str(folder / "front.mp4")) as src:
        temp = Path(tmp) / "preview.mp4"
        video = src.streams.video[0]
        with av.open(str(temp), "w") as dst, (folder / "front.jsonl").open() as rows:
            stream = dst.add_stream("libx264", rate=video.average_rate or 25)
            w, h = video.codec_context.width, video.codec_context.height
            scale = min(960 / w, 600 / h, 6)
            width, height = [max(2, int(n * scale / 2) * 2) for n in (w, h)]
            stream.codec_context.width = width
            stream.codec_context.height = height
            stream.codec_context.pix_fmt = "yuv420p"
            for i, (frame, line) in enumerate(zip(src.decode(video=0), rows, strict=True)):
                row = json.loads(line)
                if row["frame_index"] != i:
                    raise ValueError("Preview requires predictions on every frame.")
                image = frame.to_image().resize((width, height))
                draw = ImageDraw.Draw(image)
                for item in row["landmarks"]:
                    if item["point"] is None:
                        continue
                    x, y = item["point"]
                    x, y = int(x * width / w), int(y * height / h)
                    draw.ellipse((x-4, y-4, x+4, y+4), fill="#42ffcb", outline="black")
                    draw.text((x+5, y-6), str(item["id"]), stroke_width=1, stroke_fill="black")
                dst.mux(stream.encode(av.VideoFrame.from_image(image)))
            dst.mux(stream.encode())
        output.hardlink_to(temp)


def run(folder, script, *args):
    result = subprocess.run([sys.executable, tools / script, *args], cwd=folder,
                            text=True, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr[-800:] or "Processing failed")
    return result.stdout


st.set_page_config(page_title="MedVision | Research", layout="wide")

PAGES = ["Home", "Patients", "Recording sessions", "AI processing", "Results", "Database"]
state = st.session_state
state.setdefault("page", "Home")
state.setdefault("history", [])


def go(page, patient=None, visit=None):
    if page != state.page:
        state.history = [] if page == "Home" else (state.history + [state.page])[-20:]
        state.page = page
    if patient:
        state.pid = patient
        state.sid = visit


def back():
    state.page = state.history.pop() if state.history else "Home"


def status(row):
    path = root / "sessions" / str(UUID(row["session_id"]))
    return {"Session": row["session_id"], "Patient": row["patient_id"],
            "Created (UTC)": row["created_utc"], "Knee": row["knee"],
            "Cameras": sum((path / (v + ".mp4")).is_file() for v in VIEWS),
            "Aligned": (path / "aligned.jsonl").is_file(),
            "Predictions": (path / "front.jsonl").is_file()}


with database() as (db, root):
    patients = [dict(r) for r in db.execute("SELECT * FROM patients ORDER BY rowid DESC")]
    visits = [dict(r) for r in db.execute("SELECT * FROM sessions ORDER BY rowid DESC")]

page = state.page
with st.sidebar:
    st.title("MedVision")
    st.caption("KNEE LANDMARK RESEARCH")
    for name in PAGES:
        st.button(name, on_click=go, args=(name,), use_container_width=True,
                  type="primary" if page == name else "secondary")
    st.divider()
    st.caption(f"Local SQLite  /  {len(patients)} patients  /  {len(visits)} sessions")
    st.caption("Synthetic data only · Experimental predictions")

if page != "Home":
    st.button("← Back", on_click=back)
st.title("Research dashboard" if page == "Home" else page)
if state.get("notice"):
    st.success(state.pop("notice"))

if page == "Home":
    summary = [status(v) for v in visits]
    for col, label, value in zip(st.columns(4), ["Patients", "Sessions", "Aligned", "With predictions"],
            [len(patients), len(visits), sum(s["Aligned"] for s in summary),
             sum(s["Predictions"] for s in summary)]):
        with col.container(border=True):
            st.metric(label, value)
    a, b = st.columns([3, 2])
    with a.container(border=True):
        st.subheader("Recording coverage")
        st.caption("Sessions grouped by number of camera files")
        st.bar_chart({"Cameras": [str(i) for i in range(5)],
                      "Sessions": [sum(s["Cameras"] == i for s in summary) for i in range(5)]},
                     x="Cameras", y="Sessions", color="#149987", height=190)
    with b.container(border=True):
        st.subheader("Quick start")
        st.button("Manage patients", on_click=go, args=("Patients",))
        st.caption("Create a synthetic visit, train on dots and run four views. This checks execution only.")
        if st.button("Run four-camera demo", type="primary"):
            try:
                if not (tools / "multiview_video.py").is_file():
                    raise ValueError(f"Missing camera tools at {tools}")
                with st.status("Creating synthetic session…", expanded=True) as progress:
                    pid = create_patient()["patient_id"]
                    sid = create_session(UUID(pid), Session(knee="left"))["session_id"]
                    target = root / "sessions" / sid
                    make_inputs(target)
                    progress.update(label="Training and processing four videos…")
                    process(target, tools, True)
                go("Results", pid, sid)
                state.notice = "Demo complete. Four views aligned across five synthetic frames."
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    st.subheader("Recent sessions")
    if not summary:
        st.info("Start a demo or register a patient.")
    for s in summary[:5]:
        a, b, c = st.columns([3, 3, 1])
        a.write(f"{s['Created (UTC)']} UTC · {s['Knee']}")
        b.write(f"{s['Patient'][:8]} · {s['Cameras']}/4 cameras")
        dest = "Results" if s["Predictions"] or s["Aligned"] else "Recording sessions"
        c.button("Open", key="open"+s["Session"], on_click=go,
                 args=(dest, s["Patient"], s["Session"]))
    st.stop()

if page == "Database":
    st.code(str(root / "registry.sqlite3"), language=None)
    st.caption("Read-only view · Dates are UTC. Video files live alongside the database.")
    for title, rows in [("Patients", patients), ("Recording sessions", visits)]:
        st.subheader(f"{title} ({len(rows)})")
        st.dataframe(rows, hide_index=True)
    st.stop()

ids = [p["patient_id"] for p in patients]
if page == "Patients":
    if st.button("Register demo patient", type="primary"):
        go("Recording sessions", create_patient()["patient_id"])
        state.notice = "Patient registered. Choose a knee to create the first session."
        st.rerun()
    query = st.text_input("Search by patient ID").strip().lower()
    ids = [key for key in ids if query in key.lower()]
if not ids:
    st.info("No matching patients. Register a demo patient on the Patients page.")
    st.stop()
selected = state.get("pid")
pid = st.selectbox("Patient ID", ids, index=ids.index(selected) if selected in ids else 0,
                   key="patient_"+page)
if selected != pid:
    state.pid, state.sid = pid, None
records = get_patient(UUID(pid))["sessions"][::-1]
if page == "Patients":
    st.subheader(f"Visit history ({len(records)})")
    if records:
        st.dataframe([status(r) for r in records], hide_index=True)
    st.button("Manage recordings", on_click=go, args=("Recording sessions", pid))
    st.stop()
if page == "Recording sessions":
    knee = st.selectbox("Knee for new session", ["left", "right", "both"])
    if st.button("Create session"):
        state.sid = create_session(UUID(pid), Session(knee=knee))["session_id"]
        state.notice = "Session created."
        st.rerun()
if not records:
    st.info("This patient has no visits. Create one under Recording sessions.")
    st.stop()
options = [r["session_id"] for r in records]
names = {r["session_id"]: f"{r['created_utc']} UTC · {r['knee']} · {r['session_id']}" for r in records}
sid = st.selectbox("Recording session", options, format_func=names.get,
                   index=options.index(state.sid) if state.get("sid") in options else 0,
                   key=page+pid+options[0])
state.sid = sid
record = records[options.index(sid)]
folder = root / "sessions" / str(UUID(sid))
for col, view in zip(st.columns(4), VIEWS):
    col.metric(view.title(), "Ready" if record["cameras"][view]["present"] else "Missing")
aligned = folder / "aligned.jsonl"
front = folder / "front.jsonl"
preview = folder / "preview.mp4"
try:
    if page == "Recording sessions" and not aligned.exists():
        with st.expander("Add synthetic camera videos", expanded=True):
            for v in VIEWS:
                dest = folder / (v + ".mp4")
                if not dest.exists():
                    file = st.file_uploader(v.title(), type=["mp4"], key=sid+v)
                    if file and st.button("Save " + v, key="save"+sid+v):
                        save_clip(file, dest)
                        st.rerun()
    if page == "Recording sessions":
        st.button("Continue to processing", on_click=go, args=("AI processing",))
        st.stop()
    if page == "AI processing":
        if aligned.exists():
            st.success("Alignment saved")
        elif all(record["cameras"][v]["present"] for v in VIEWS):
            st.caption("Simultaneous starts assumed · 20 ms tolerance")
            if st.button("Align four recordings"):
                with st.spinner("Matching timestamps…"):
                    run(folder, "multiview_video.py", *(v+".mp4" for v in VIEWS), "--output", aligned)
                st.rerun()
        else:
            st.info("Upload all four clips for alignment. Front inference needs only the front clip.")
        if front.exists():
            st.success("Front predictions saved")
        if (folder / "front.mp4").exists() and not front.exists():
            st.subheader("Front-view inference")
            models = sorted((camera / "results").rglob("*.pt"))
            if models:
                model = st.selectbox("Trusted local checkpoint", models)
                mask = st.file_uploader("Full-frame binary mask (PNG)", type=["png"], key=sid+"mask")
                if mask and st.button("Predict front landmarks"):
                    with TemporaryDirectory(dir=folder) as tmp:
                        path = Path(tmp) / "mask.png"
                        path.write_bytes(mask.getvalue())
                        run(folder, "predict_anterior_video.py", model.resolve(), "front.mp4", path, "--output", front)
                    st.rerun()
            else:
                st.info("Place a trusted anterior checkpoint in the camera checkout's results folder.")
        st.button("View results", on_click=go, args=("Results",))
        st.stop()
    if not aligned.exists() and not front.exists():
        st.info("No outputs for this visit yet. Open AI processing to begin.")
    if aligned.exists():
        counts = dict.fromkeys(VIEWS, 0)
        with aligned.open() as rows:
            for line in rows:
                for view, data in json.loads(line)["views"].items():
                    counts[view] += int(data is not None)
        st.subheader("Matched frames")
        st.dataframe([counts], hide_index=True)
        with st.expander("First aligned frame"):
            with aligned.open() as rows:
                st.json(json.loads(next(rows)))
    if front.exists():
        st.subheader("Front-view candidates")
        with front.open() as rows:
            first = json.loads(next(rows))
        st.caption("First frame · IDs 1–12 · Coordinates in original frame pixels")
        st.dataframe(first["landmarks"])
        if not preview.exists() and st.button("Build annotated preview"):
            overlay(folder)
            st.rerun()
        if preview.exists():
            st.video(str(preview), loop=True)
        if (folder / "report.json").exists():
            with st.expander("Evaluation report · synthetic example only"):
                st.json(json.loads((folder / "report.json").read_text()))
except Exception as exc:
    st.error(f"Unable to process this session: {exc}")
