"""Local MedVision research console. Run from the registry checkout."""
import json
from datetime import datetime, timezone
import sqlite3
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

PAGES = ["Home", "Patients", "Recording sessions", "AI processing", "Gait analysis", "Results", "Database"]
state = st.session_state
state.setdefault("page", "Home")
state.setdefault("history", [])


def go(page, patient=None, visit=None):
    if page != state.page:
        state.history = [] if page == "Home" else (state.history + [state.page])[-20:]
        state.page = page
    if patient:
        state.pop("search_"+page, None)
        state.pop("patient_"+page+"_", None)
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


def empty_folder(path):
    try:
        return (path.is_dir() and path.resolve() == path
                and next(path.iterdir(), None) is None)
    except OSError:
        return False


def backup_registry(root):
    backups = root / "backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    backup = backups / f"registry-{stamp}.sqlite3"
    source = sqlite3.connect(str(root / "registry.sqlite3"))
    try:
        target = sqlite3.connect(str(backup))
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    return backup


def delete_unused_patient(patient_id):
    with database() as (conn, directory):
        conn.execute("BEGIN IMMEDIATE")
        if directory != root or conn.execute(
            "SELECT 1 FROM sessions WHERE patient_id=?", (patient_id,)
        ).fetchone():
            raise ValueError("Patient has a session or registry changed. Refresh the page.")
        backup = backup_registry(root)
        changed = conn.execute("DELETE FROM patients WHERE patient_id=?", (patient_id,))
        if changed.rowcount != 1:
            raise ValueError("Patient no longer exists. Refresh the page.")
    return backup


def remove_empty(pid, sid):
    folder = root / "sessions" / str(UUID(sid))
    with database() as (conn, directory):
        conn.execute("BEGIN IMMEDIATE")
        if directory != root or not empty_folder(folder):
            raise ValueError("Folder missing, inaccessible or contains files. Nothing deleted.")
        backup = backup_registry(root)
        deleted = conn.execute("DELETE FROM sessions WHERE session_id=? AND patient_id=?", (sid, pid))
        if deleted.rowcount != 1:
            raise ValueError("Session changed. Refresh the page.")
        folder.rmdir()  # Atomic refusal if any files appeared during confirmation.
        try:
            conn.commit()
        except sqlite3.Error:
            folder.mkdir(exist_ok=True)
            raise
    return backup


def cleanup(rows):
    eligible = [r for r in rows if empty_folder(root / "sessions" / str(UUID(r["session_id"])))]
    if not eligible:
        st.caption("No empty session folders available for deletion.")
        return
    with st.expander(f"Delete empty sessions ({len(eligible)})"):
        st.caption("Only completely empty folders qualify. Each deletion backs up SQLite and keeps the patient.")
        for row in eligible:
            key = row["session_id"]
            st.write(f"**{row['knee'].title()} knee** · {row['created_utc']} UTC · Patient {row['patient_id'][:8]}")
            st.caption(f"Session {key}")
            if st.checkbox("Confirm removal of this empty session", key="confirm"+key):
                if st.button("Delete empty session", key="delete"+key):
                    try:
                        backup = remove_empty(row["patient_id"], key)
                    except (OSError, ValueError, sqlite3.Error) as exc:
                        st.error(str(exc))
                    else:
                        if state.get("sid") == key:
                            state.sid = None
                        state.notice = f"Removed empty session {key[:8]}. Backup saved to {backup}"
                        st.rerun()


st.markdown("""
<style>
.block-container {max-width:1350px;padding-top:3.7rem}
[data-testid="stSidebar"] {background:#10293a}
[data-testid="stSidebar"] :is(p,h1,h2,span){color:#edf7fc}
[data-testid="stSidebar"] button {background:#17384c;border:1px solid #285067;
justify-content:flex-start;padding:.6rem 1rem;border-radius:10px}
[data-testid="stSidebar"] button:hover {background:#205568}
button[kind="primary"],[data-testid="stSidebar"] button[kind="primary"]{
background:#08786f;border-color:#08786f;color:white}
[data-testid="stMetric"] {border-left:4px solid #13a89c;padding-left:16px}
[data-testid="stMetricValue"] {font-weight:650}
h1 {font-size:2.05rem!important;letter-spacing:-.04em}
h3 {font-size:1.15rem!important}
</style>
""", unsafe_allow_html=True)
with database() as (db, root):
    patients = [dict(r) for r in db.execute("SELECT * FROM patients ORDER BY rowid DESC")]
    visits = [dict(r) for r in db.execute("SELECT * FROM sessions ORDER BY rowid DESC")]

page = state.page
with st.sidebar:
    st.title("MedVision")
    st.caption("KNEE LANDMARK RESEARCH")
    for name, icon in zip(PAGES, ["dashboard", "group", "videocam", "memory", "directions_walk", "analytics", "storage"]):
        st.button("Knee landmarks" if name == "AI processing" else name, icon=f":material/{icon}:", on_click=go, args=(name,), use_container_width=True,
                  type="primary" if page == name else "secondary")
    st.divider()
    st.caption(f"Local SQLite  /  {len(patients)} patients  /  {len(visits)} sessions")
    st.caption("Synthetic data only · Experimental predictions")

if page != "Home":
    st.button("← Back", on_click=back)
st.title("Research dashboard" if page == "Home" else page)
if state.get("notice"):
    st.success(state.pop("notice"))

if page == "Gait analysis":
    import gait
    gait.app(camera)
    st.stop()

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
    filt = st.radio("Show sessions", ["All", "Four cameras", "Partial", "No videos"], horizontal=True, label_visibility="collapsed")
    summary = [s for s in summary if filt == "All" or filt == ("Four cameras" if s["Cameras"] == 4 else "Partial" if s["Cameras"] else "No videos")]
    if not summary:
        st.info("No sessions in this view.")
    for s in summary[:5]:
        a, b, badge, c = st.columns([3, 2.5, 2, 1.2], vertical_alignment="center")
        label = "Predicted" if s["Predictions"] else "Aligned" if s["Aligned"] else "Ready" if s["Cameras"] == 4 else "Incomplete" if s["Cameras"] else "No videos"
        color = "green" if label in ("Predicted", "Aligned") else "blue" if label == "Ready" else "orange"
        badge.markdown(f":{color}-badge[{label}]")
        a.write(f"{s['Created (UTC)']} UTC · {s['Knee']}")
        b.write(f"{s['Patient'][:8]} · {s['Cameras']}/4 cameras")
        dest = "Results" if s["Predictions"] or s["Aligned"] else "Recording sessions"
        c.button("Open", key="open"+s["Session"], on_click=go,
                 args=(dest, s["Patient"], s["Session"]))
    st.stop()

if page == "Database":
    st.code(str(root / "registry.sqlite3"), language=None)
    cleanup(visits)
    linked = {v["patient_id"] for v in visits}
    unused = [p for p in patients if p["patient_id"] not in linked]
    if unused:
        with st.expander(f"Delete patients without sessions ({len(unused)})"):
            st.caption("Only unused demo IDs are eligible. A database backup is saved before removal.")
            for patient in unused:
                key = patient["patient_id"]
                st.code(key, language=None)
                st.caption(f"Created {patient['created_utc']} UTC · 0 sessions")
                if st.checkbox("Confirm removal of this patient ID", key="confirm-p-"+key):
                    if st.button("Delete patient", key="delete-p-"+key):
                        try:
                            backup = delete_unused_patient(key)
                        except (OSError, ValueError, sqlite3.Error) as exc:
                            st.error(str(exc))
                        else:
                            if state.get("pid") == key:
                                state.pid = state.sid = None
                            state.notice = f"Deleted unused ID {key[:8]}. Backup saved to {backup}"
                            st.rerun()
    st.caption("Read-only view · Dates are UTC. Video files live alongside the database.")
    for title, rows in [("Patients", patients), ("Recording sessions", visits)]:
        st.subheader(f"{title} ({len(rows)})")
        st.dataframe(rows, hide_index=True)
    st.stop()

if page == "AI processing":
    raw_dir = camera / "data" / "raw"
    clips = sorted(raw_dir.rglob("*.mp4"))
    if clips:
        with st.expander("Source video review", expanded=True):
            st.caption("Local playback and frame timing only. No landmark predictions or database writes.")
            clip = st.selectbox("Source recording", clips, format_func=lambda f: str(f.relative_to(raw_dir)))
            if st.checkbox("Inspect recording", key="review"+str(clip)):
                try:
                    with av.open(str(clip)) as src:
                        stream = src.streams.video[0]
                        limit = min(stream.frames or 300, 300)
                        index = st.slider("Frame index · first 300 frames", 0, limit-1, 0,
                                          key="frame"+str(clip)) if limit > 1 else 0
                        left, right = st.columns(2)
                        left.video(str(clip), muted=True, loop=True)
                        for number, frame in enumerate(src.decode(video=0)):
                            if number == index:
                                right.image(frame.to_image(), use_container_width=True)
                                timing = f"{frame.time*1000:.2f} ms" if frame.time is not None else "unknown"
                                fps = float(stream.average_rate) if stream.average_rate else None
                                st.caption(f"{frame.width} × {frame.height} · {fps or 'Unknown'} fps · Frame {index} · PTS {timing}")
                                break
                        else:
                            st.warning("This frame is past the end of the clip.")
                except (OSError, ValueError, IndexError, av.FFmpegError) as exc:
                    st.error(f"Could not decode this recording: {exc}")
    with st.expander("Local input check", expanded=False):
        st.caption("File inventory only. No videos are uploaded or processed here.")
        st.code(str(camera.resolve()), language=None)
        for title, base, pattern in [
            ("Recordings", "data/raw", "*.mp4"),
            ("Checkpoints", "results", "*.pt"),
            ("Possible masks", "data", "*mask*.png"),
        ]:
            files = sorted((camera / base).rglob(pattern))
            st.write(f"**{title}** · {len(files)}")
            if files:
                st.code("\n".join(str(f.relative_to(camera)) for f in files[:12]), language=None)
        st.caption("Check the mask size and view before inference. A debug checkpoint cannot establish accuracy.")

def normalized(value):
    return "".join(value.lower().split()).replace("-", "").strip("{}")


ids = [p["patient_id"] for p in patients]
counts = dict.fromkeys(ids, 0)
for visit in visits:
    counts[visit["patient_id"]] += 1
if page == "Patients" and st.button("Register demo patient", type="primary"):
    go("Recording sessions", create_patient()["patient_id"])
    state.notice = "Patient registered. Choose a knee to create the first session."
    st.rerun()
if not ids:
    st.info("Register a demo patient on the Patients page.")
    st.stop()

query = normalized(st.text_input("Search by patient ID", key="search_"+page,
                                 placeholder="Paste a full ID or the first 8 characters and press Enter"))
matches = [key for key in ids if query in normalized(key)]
if not matches:
    st.warning("No matching patient ID. Check the ID or clear the search. Session IDs are separate.")
    st.stop()
selected = state.get("pid")
work = page in ("AI processing", "Results")
if work and selected not in matches:
    selected = next((v["patient_id"] for v in visits if v["patient_id"] in matches), None)
pid = st.selectbox("Patient ID", matches,
                   index=matches.index(selected) if selected in matches else 0,
                   key=f"patient_{page}_{query}")
if state.get("pid") != pid:
    state.pid, state.sid = pid, None
records = get_patient(UUID(pid))["sessions"][::-1]
st.caption(f"{len(matches)} matching ID(s) · Selected patient {pid[:8]} · {len(records)} session(s)")
if page == "Patients":
    st.subheader(f"Visit history ({len(records)})")
    if records:
        st.dataframe([status(r) for r in records], hide_index=True)
        for r in records:
            visit_id = r["session_id"]
            a, b, c = st.columns([3, 2, 2])
            a.write(f"{r['created_utc']} UTC · {r['knee']} · {visit_id[:8]}")
            b.button("Process", key="process"+visit_id, on_click=go, args=("AI processing", pid, visit_id))
            c.button("Results", key="results"+visit_id, on_click=go, args=("Results", pid, visit_id))
    st.button("Manage recordings", on_click=go, args=("Recording sessions", pid, state.get("sid")))
    st.stop()
if page == "Recording sessions":
    knee = st.selectbox("Knee for new session", ["left", "right", "both"])
    if st.button("Create session"):
        state.sid = create_session(UUID(pid), Session(knee=knee))["session_id"]
        state.notice = "Session created."
        st.rerun()
if not records:
    if work:
        st.info(f"Patient {pid[:8]} has no sessions yet. Create a session or open a saved visit below.")
        st.button("Go to recording sessions", on_click=go, args=("Recording sessions", pid))
        if visits:
            st.subheader("Saved visits across all patients")
            for v in visits:
                info = status(v)
                label = "Predictions" if info["Predictions"] else "Aligned" if info["Aligned"] else "No outputs"
                st.button(f"Open {v['patient_id'][:8]} · {v['created_utc']} UTC · {v['knee']} · {info['Cameras']}/4 cameras · {label}",
                          key="visit"+v["session_id"], on_click=go, args=(page, v["patient_id"], v["session_id"]))
    else:
        st.info("Choose the knee above and click Create session to add videos.")
    st.stop()
options = [r["session_id"] for r in records]
names = {r["session_id"]: f"{r['created_utc']} UTC · {r['knee']} · {r['session_id']}" for r in records}
sid = st.selectbox("Recording session", options, format_func=names.get,
                   index=options.index(state.sid) if state.get("sid") in options else 0,
                   key=page+pid+options[0]+query)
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
