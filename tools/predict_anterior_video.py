"""Predict anterior landmarks on a recorded video and write timestamped JSON Lines."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from predict_anterior import load_mask, load_model, predict_landmarks


def video_predictions(container, model, mask, roi=None, every_n_frames=1):
    if not container.streams.video:
        raise ValueError("The input has no video stream.")

    first_time = previous_time = None
    for frame_index, frame in enumerate(container.decode(video=0)):
        if frame.pts is None or frame.time_base is None:
            raise ValueError(f"Frame {frame_index} has no presentation timestamp.")
        frame_time = frame.pts * frame.time_base
        if previous_time is not None and frame_time < previous_time:
            raise ValueError(f"Frame {frame_index} has an out-of-order presentation timestamp.")
        previous_time = frame_time
        if first_time is None:
            first_time = frame_time
        if frame_index % every_n_frames:
            continue

        x, y, width, height = roi or (0, 0, frame.width, frame.height)
        if x + width > frame.width or y + height > frame.height:
            raise ValueError(f"The crop extends outside video frame {frame_index}.")
        if mask.size != (width, height):
            raise ValueError("The mask dimensions must match the crop or the full video frame.")

        image = frame.to_image()
        crop = image.crop((x, y, x + width, y + height)) if roi else image
        landmarks = predict_landmarks(model, crop, mask)
        for landmark in landmarks:
            if landmark["point"] is not None:
                px, py = landmark["point"]
                landmark["point"] = [px + x, py + y]

        yield {
            "frame_index": frame_index,
            "timestamp_ms": round(float((frame_time - first_time) * 1000), 3),
            "landmarks": landmarks,
        }

    if first_time is None:
        raise ValueError("The video contains no decodable frames.")


def write_predictions(output, predictions):
    output.parent.mkdir(parents=True, exist_ok=True)
    handle = NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    temporary_path = Path(handle.name)
    count = 0
    try:
        with handle:
            for count, row in enumerate(predictions, start=1):
                handle.write(json.dumps(row, allow_nan=False) + "\n")
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("video", type=Path)
    parser.add_argument("mask", type=Path, help="Binary mask aligned with the crop or video frame.")
    parser.add_argument("--output", type=Path, required=True, help="Destination JSONL file.")
    parser.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    parser.add_argument("--every-n-frames", type=int, default=1, help="Process every Nth decoded frame.")
    args = parser.parse_args()

    if args.every_n_frames < 1:
        parser.error("--every-n-frames must be positive.")
    if args.roi and (min(args.roi[:2]) < 0 or min(args.roi[2:]) < 1):
        parser.error("--roi requires nonnegative X and Y and positive WIDTH and HEIGHT.")
    if args.output.resolve() in {path.resolve() for path in (args.checkpoint, args.video, args.mask)}:
        parser.error("--output must be separate from the input files.")

    try:
        import av
    except ImportError:
        parser.error("Video decoding requires PyAV. Install it with python -m pip install av.")

    try:
        mask = load_mask(args.mask)
        model = load_model(args.checkpoint)
        with av.open(str(args.video)) as container:
            rows = video_predictions(container, model, mask, args.roi, args.every_n_frames)
            count = write_predictions(args.output, rows)
    except (OSError, av.FFmpegError, ValueError, KeyError, RuntimeError) as error:
        parser.error(str(error))

    print(f"Saved {count} frame predictions to {args.output}")


if __name__ == "__main__":
    main()
