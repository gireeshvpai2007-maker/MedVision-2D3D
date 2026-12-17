"""Measure anterior landmark error on manually labeled video frames."""

import argparse
import json
import math
from pathlib import Path
from statistics import mean, median


ANTERIOR_IDS = range(1, 13)


def index_frames(rows, source):
    frames = {}
    for row in rows:
        index = row["frame_index"]
        if type(index) is not int or index < 0 or index in frames:
            raise ValueError(f"{source} has an invalid or duplicate frame index: {index!r}.")
        frames[index] = row
    return frames


def coordinates(point):
    if (
        not isinstance(point, list)
        or len(point) != 2
        or any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in point)
    ):
        raise ValueError(f"Expected a nonnegative pixel pair [x, y], received {point!r}.")
    return point


def summarize(errors):
    matched = [error for error in errors if error is not None]
    return {
        "labeled_points": len(errors),
        "matched_points": len(matched),
        "missing_predictions": len(errors) - len(matched),
        "mean_pixel_error": mean(matched) if matched else None,
        "median_pixel_error": median(matched) if matched else None,
    }


def evaluate(predictions, labels):
    predicted_frames = index_frames(predictions, "Predictions")
    labeled_frames = index_frames(labels, "Labels")
    errors_by_id = {landmark_id: [] for landmark_id in ANTERIOR_IDS}
    evaluated_frames = 0
    for index, label in labeled_frames.items():
        points = label["points"]
        if not isinstance(points, list) or len(points) != 20 or any(point is not None for point in points[12:]):
            raise ValueError(f"Frame {index} requires 20 label slots with IDs 13–20 set to null.")
        if all(point is None for point in points):
            continue
        if index not in predicted_frames:
            raise ValueError(f"Frame {index} has labels but no prediction row. Rerun inference including that frame.")
        evaluated_frames += 1

        frame_predictions = {}
        for landmark in predicted_frames[index]["landmarks"]:
            landmark_id = landmark["id"]
            if type(landmark_id) is not int or landmark_id not in ANTERIOR_IDS or landmark_id in frame_predictions:
                raise ValueError(f"Frame {index} has an invalid or duplicate landmark ID: {landmark_id!r}.")
            frame_predictions[landmark_id] = landmark["point"]

        for landmark_id in ANTERIOR_IDS:
            target = points[landmark_id - 1]
            if target is None:
                continue
            target = coordinates(target)
            prediction = frame_predictions.get(landmark_id)
            error = math.dist(target, coordinates(prediction)) if prediction is not None else None
            errors_by_id[landmark_id].append(error)

    overall = [error for errors in errors_by_id.values() for error in errors]
    if not overall:
        raise ValueError("There are no labeled anterior landmarks to evaluate.")
    return {
        "evaluated_frames": evaluated_frames,
        "overall": summarize(overall),
        "per_landmark": {str(landmark_id): summarize(errors) for landmark_id, errors in errors_by_id.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predictions", type=Path, help="JSONL from predict_anterior_video.py.")
    parser.add_argument("labels", type=Path, help="JSON array of manually labeled frames in full-frame pixels.")
    args = parser.parse_args()
    try:
        with args.predictions.open(encoding="utf-8-sig") as source:
            predictions = [json.loads(line) for line in source if line.strip()]
        labels = json.loads(args.labels.read_text(encoding="utf-8-sig"))
        if not isinstance(labels, list):
            raise ValueError("Labels must be a JSON array of frame objects.")
        report = evaluate(predictions, labels)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
