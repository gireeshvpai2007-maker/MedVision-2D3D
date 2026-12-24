"""Run the README example on synthetic data only, in a separate demo registry."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import av
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.main import app

VIEWS = ("front", "rear", "left", "right")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def make_inputs(folder):
    # Twelve artificial dots exercise the data formats without using knee images.
    points = [[x, y] for y in (16, 32, 48) for x in (8, 24, 40, 56)] + [None] * 8
    image = Image.new("RGB", (64, 64), "black")
    draw = ImageDraw.Draw(image)
    for x, y in points[:12]:
        draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill="white")
    image.save(folder / "dots.png")
    write_json(folder / "debug.json", [{"image": "dots.png", "points": points}])
    write_json(folder / "labels.json", [{"frame_index": 0, "points": points}])
    config = {}
    for index, name in enumerate(VIEWS):
        mask_name = name + "_mask.png"
        Image.new("L", image.size, 255).save(folder / mask_name)
        config[name] = {"mask": mask_name}
        with av.open(str(folder / (name + ".mp4")), "w") as video:
            stream = video.add_stream("mpeg4", rate=10)
            stream.codec_context.width = stream.codec_context.height = 64
            stream.codec_context.pix_fmt = "yuv420p"
            for frame_index in range(5):
                view = image.copy()
                view.putpixel((index * 8, frame_index), (255, 255, 255))
                video.mux(stream.encode(av.VideoFrame.from_image(view)))
            video.mux(stream.encode())
    write_json(folder / "views.json", config)


def process(folder, tools, with_model):
    def run(script, *args, **options):
        return subprocess.run([sys.executable, tools / script, *args], cwd=folder,
                              check=True, **options)

    extra = []
    if with_model:
        run("train_landmarks.py", "debug.json", "--steps", "1", "--output", "debug")
        checkpoint = "debug/debug_model.pt"
        extra = ["--checkpoint", checkpoint, "--views", "views.json"]
    run("multiview_video.py", *(name + ".mp4" for name in VIEWS),
        "--output", "aligned.jsonl", *extra)
    rows = [json.loads(line) for line in (folder / "aligned.jsonl").read_text().splitlines()]
    if len(rows) != 5:
        raise RuntimeError("Expected five synchronized rows")
    for index, row in enumerate(rows):
        for name in VIEWS:
            record = row["views"][name]
            if not record or record["frame_index"] != index:
                raise RuntimeError(f"Unexpected {name} match at frame {index}")
            if with_model and len(record["landmarks"]) != 12:
                raise RuntimeError("Expected twelve anterior landmark slots")
    if with_model:
        run("predict_anterior_video.py", checkpoint, "front.mp4", "front_mask.png",
            "--output", "front.jsonl")
        result = run("evaluate_anterior_video.py", "front.jsonl", "labels.json",
                     capture_output=True, text=True)
        report = json.loads(result.stdout)
        if report["overall"]["labeled_points"] != 12:
            raise RuntimeError("Expected twelve synthetic labels")
        write_json(folder / "report.json", report)
        print("Checked the prediction and evaluation formats. Synthetic errors have no clinical meaning.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("camera_dir", type=Path, help="Root of the camera checkout")
    parser.add_argument("--with-model", action="store_true", help="Also exercise PyTorch and evaluation")
    args = parser.parse_args()
    tools = args.camera_dir.resolve() / "tools"
    if not (tools / "multiview_video.py").is_file():
        parser.error("Pass the camera checkout containing tools/multiview_video.py")
    root = Path.home() / ".medvision-demo"
    os.environ["MEDVISION_DATA_DIR"] = str(root)
    with TestClient(app) as client:
        patient = client.post("/patients").raise_for_status().json()["patient_id"]
        path = f"/patients/{patient}"
        session = client.post(path + "/sessions", json={"knee": "left"}).raise_for_status().json()
        folder = root / "sessions" / session["session_id"]
        print(f"Patient ID: {patient}\nSession ID: {session['session_id']}\nFolder: {folder}", flush=True)
        make_inputs(folder)
        process(folder, tools, args.with_model)
        saved = client.get(path).raise_for_status().json()["sessions"][0]
        if not saved["results"]["present"] or not all(saved["cameras"][v]["present"] for v in VIEWS):
            raise RuntimeError("Missing registry files")
        print("PASS: 4 cameras, 5 aligned frames, registry files present")
        print(f"With the demo API running, open http://127.0.0.1:8000{path}")


if __name__ == "__main__":
    main()
