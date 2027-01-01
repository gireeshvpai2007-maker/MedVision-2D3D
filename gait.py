"""MedVision phase 1. Run python gait.py --test or python -m streamlit run gait.py."""

import hashlib
import io
import json
import math
from pathlib import Path
import sys
import urllib.request

URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
DIGEST = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"


def flexion(hip, knee, ankle):
    # Follow the thigh down to the knee and then the shank down to the ankle.
    a, b = knee[0]-hip[0], knee[1]-hip[1]
    c, d = ankle[0]-knee[0], ankle[1]-knee[1]
    if min(math.hypot(a, b), math.hypot(c, d)) < 1e-6:
        return None
    return math.degrees(math.atan2(abs(a*d-b*c), a*c+b*d))


def estimate(points, ids, width, height):
    joints = []
    for i in ids:
        p = points[i]
        if not (p.visibility >= 0.6 and p.presence >= 0.6 and 0 <= p.x <= 1 and 0 <= p.y <= 1):
            return None, []
        joints.append((p.x*width, p.y*height))
    return flexion(*joints), joints


def weights():
    path = Path.home() / ".medvision-models" / "pose_lite.task"
    if path.exists():
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=45) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Model checksum mismatch. Check the local model and download source.")
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
    return data


def analyze(source):
    import av
    import mediapipe as mp
    from PIL import ImageDraw
    vision = mp.tasks.vision
    options = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=weights()),
        running_mode=vision.RunningMode.VIDEO, num_poses=1)
    rows, previews = [], []
    first, previous, i_ms = None, -1, -1
    with av.open(source) as video, vision.PoseLandmarker.create_from_options(options) as detector:
        for i, frame in enumerate(video.decode(video=0)):
            if frame.time is None:
                raise ValueError("Missing video timestamps")
            if first is None:
                first = frame.time
            t = (frame.time-first)*1000
            if t <= previous:
                raise ValueError("Video timestamps must increase")
            previous = t
            rgb = frame.to_ndarray(format="rgb24")
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            i_ms = max(round(t), i_ms + 1)
            poses = detector.detect_for_video(image, i_ms).pose_landmarks
            row = dict(frame=i, time_ms=round(t, 3))
            preview = i % 5 == 0 and len(previews) < 100
            if preview:
                picture = frame.to_image()
                picture.thumbnail((680, 540))
                draw = ImageDraw.Draw(picture)
            for side, ids, color in (("left", (23,25,27), "#28ffc9"), ("right", (24,26,28), "#ffbb45")):
                angle, joints = estimate(poses[0], ids, frame.width, frame.height) if poses else (None, [])
                row[side+"_deg"] = None if angle is None else round(angle, 2)
                if preview and angle is not None:
                    xy = [(x*picture.width/frame.width, y*picture.height/frame.height) for x,y in joints]
                    draw.line(xy, fill=color, width=4)
                    for x,y in xy:
                        draw.ellipse((x-4,y-4,x+4,y+4), fill=color)
                    draw.text(xy[1], f"{side[0].upper()} {angle:.1f} deg", fill=color, stroke_width=2, stroke_fill="black")
            if preview:
                previews.append((i, picture))
            rows.append(row)
    if not rows:
        raise ValueError("No video frames decoded")
    return rows, previews


def app(camera=None):
    import streamlit as st
    import pandas as pd
    if camera is None:
        st.set_page_config(page_title="MedVision | Gait", layout="wide")
        st.title("MedVision / Knee flexion")
    st.caption("2D projected bend · Straight leg = 0° · Research prototype only")
    st.info("Use a stationary side view of one walker. Front views are for testing only. Low-confidence joints are left blank. This estimate cannot distinguish hyperextension.")
    files = sorted((camera / "data/raw").rglob("*.mp4")) if camera else []
    if files and st.radio("Video source", ["Upload", "Local recordings"], horizontal=True) == "Local recordings":
        path = st.selectbox("Recording", files, format_func=lambda f: str(f.relative_to(camera)))
        if not st.checkbox("Analyse selected recording"):
            return
        data = path.read_bytes()
    else:
        clip = st.file_uploader("Upload an MP4 to start automatically", type=["mp4"])
        if clip is None:
            return
        data = clip.getvalue()
    key = hashlib.sha256(data).hexdigest()
    st.caption("First run downloads the Google pose model. Video processing stays local.")
    saved = st.session_state.get("analysis")
    if not saved or saved[0] != key:
        with st.spinner("Estimating pose and measuring knee angles…"):
            try:
                saved = (key, *analyze(io.BytesIO(data)))
                st.session_state.analysis = saved
            except Exception as exc:
                st.error(f"Analysis failed ({type(exc).__name__}): {exc}")
                st.button("Retry analysis")
                return
    _, rows, previews = saved
    df = pd.DataFrame(rows)
    has_angles = df[["left_deg", "right_deg"]].notna().any(axis=1)
    if not has_angles.any():
        st.warning("No reliable angles found. Use one walker in a clear side view with hips, knees and ankles visible throughout.")
    else:
        first = int(has_angles.idxmax())
        idx = int(st.number_input("Frame number", 0, len(rows)-1, first, key="gait_frame_"+key))
        st.caption(f"Timestamp {rows[idx]['time_ms']} ms · Estimated 2D flexion")
        for col, side in zip(st.columns(2), ["left", "right"]):
            value = rows[idx][side+"_deg"]
            col.metric(side.title()+" knee", "Unavailable" if value is None else f"{value:.1f}°")
        st.subheader("Projected flexion by time")
        st.line_chart(df, x="time_ms", y=[s for s in ["left_deg","right_deg"] if df[s].notna().any()])
    with st.expander("Source video"):
        st.video(data)
    with st.expander("All frame measurements"):
        st.dataframe(df)
    for col, side in zip(st.columns(2), ["left","right"]):
        vals = df[side+"_deg"].dropna()
        col.metric(side.title()+" · frames with estimates", f"{len(vals)} / {len(rows)}")
        if len(vals):
            col.write(f"Observed range {vals.min():.1f}° to {vals.max():.1f}°")
    st.caption("Preview sampled every fifth frame, up to 100 samples. Exports include every frame.")
    k = st.selectbox("Preview frame", range(len(previews)), format_func=lambda n: str(previews[n][0]))
    st.image(previews[k][1])
    st.download_button("Download CSV", df.to_csv(index=False), "gait.csv")
    st.download_button("Download JSON", json.dumps(rows), "gait.json")


if __name__ == "__main__":
    if "--test" in sys.argv:
        for ankle, expected in [((0,2),0), ((1,2),45), ((1,1),90), ((-1,1),90), ((0,1),None)]:
            actual = flexion((0,0),(0,1),ankle)
            if actual != expected:
                raise AssertionError((actual, expected))
        print("PASS: straight, 45 degrees, both right angles and missing segment")
    else:
        app()
