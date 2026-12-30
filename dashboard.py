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
st.title("MedVision  /  Research sessions")
st.caption("Local prototype · Synthetic data only · Predictions are experimental")
with database() as (db, root):
    patients = [dict(r) for r in db.execute("SELECT * FROM patients ORDER BY rowid DESC")]
    visits = [dict(r) for r in db.execute("SELECT * FROM sessions ORDER BY rowid DESC")]
with st.sidebar:
    st.header("Research registry")
    st.caption("SQLite database")
    st.code(str(root / "registry.sqlite3"), language=None)
    st.metric("Patients", len(patients))
    st.metric("Recording sessions", len(visits))
    if st.button("Register demo patient"):
        st.session_state.patient = create_patient()["patient_id"]
        st.rerun()
    if st.button("Run four-camera demo", type="primary"):
        if not (tools / "multiview_video.py").exists():
            st.error(f"Camera tools missing at {tools}")
        else:
            with st.spinner("Generating clips and running the shared model…"):
                pid = create_patient()["patient_id"]
                st.session_state.patient = pid
                sid = create_session(UUID(pid), Session(knee="left"))["session_id"]
                target = root / "sessions" / sid
                try:
                    make_inputs(target)
                    process(target, tools, True)
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    st.caption("Each demo creates a new synthetic patient and visit. One training step uses artificial dots.")
with st.expander("Inspect SQLite records"):
    st.write("Patients")
    st.dataframe(patients)
    st.write("Sessions")
    st.dataframe(visits)
if not patients:
    st.info("Run the four-camera demo or register a demo patient in the sidebar.")
    st.stop()
pid = st.selectbox("Patient ID", [p["patient_id"] for p in patients], key="patient")
a, b = st.columns([2, 1])
knee = a.selectbox("Knee", ["left", "right", "both"])
if b.button("Create session"):
    create_session(UUID(pid), Session(knee=knee))
    st.rerun()
records = get_patient(UUID(pid))["sessions"][::-1]
if not records:
    st.info("Create a session to add clips.")
    st.stop()
record = st.selectbox("Recording session", records, format_func=lambda r:
                      f"{r['created_utc']} UTC   /   {r['knee']}   /   {r['session_id']}")
sid = record["session_id"]
folder = root / "sessions" / str(UUID(sid))
st.caption(str(folder))
for col, view in zip(st.columns(4), VIEWS):
    col.metric(view.title(), "Ready" if record["cameras"][view]["present"] else "Missing")
aligned = folder / "aligned.jsonl"
front = folder / "front.jsonl"
preview = folder / "preview.mp4"
if aligned.exists():
    counts = dict.fromkeys(VIEWS, 0)
    with aligned.open() as rows:
        for line in rows:
            for view, data in json.loads(line)["views"].items():
                counts[view] += int(data is not None)
    st.success(f"Frame counts after alignment  ·  {counts}")
    with st.expander("First aligned frame"):
        with aligned.open() as rows:
            st.json(json.loads(next(rows)))
try:
    if not aligned.exists():
        with st.expander("Add synthetic camera videos", expanded=True):
            for v in VIEWS:
                dest = folder / (v + ".mp4")
                if not dest.exists():
                    file = st.file_uploader(v.title(), type=["mp4"], key=sid+v)
                    if file and st.button("Save " + v, key="save"+sid+v):
                        save_clip(file, dest)
                        st.rerun()
        if all(record["cameras"][v]["present"] for v in VIEWS):
            st.caption("Assumes simultaneous starts. Tolerance 20 ms. Separate takes cannot verify synchronization.")
            if st.button("Align four recordings"):
                run(folder, "multiview_video.py", *(v+".mp4" for v in VIEWS), "--output", aligned)
                st.rerun()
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
