import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "models" / "knee_landmark"))

from decode import decode_heatmaps
from model import KneeLandmarkModel


ANTERIOR_IDS = range(1, 13)
HEATMAP_SIZE = 32
GRID_Y, GRID_X = torch.meshgrid(
    torch.arange(HEATMAP_SIZE), torch.arange(HEATMAP_SIZE), indexing="ij"
)


@dataclass
class Sample:
    image: str
    path: Path
    size: tuple[int, int]
    points: list
    subject_id: str | None


def load_samples(manifest, pilot):
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{manifest} must contain a nonempty list of images.")

    samples = []
    for row in rows:
        path = (manifest.parent / row["image"]).resolve(strict=True)
        with Image.open(path) as image:
            width, height = image.size
        subject_id = row.get("subject_id")
        if pilot and (
            not isinstance(subject_id, str)
            or not subject_id
            or subject_id != subject_id.strip()
        ):
            raise ValueError(f"{path} requires a nonempty subject_id without surrounding spaces.")

        points = row["points"]
        if not isinstance(points, list) or len(points) != 20:
            raise ValueError(f"{path} must have exactly 20 landmark entries.")
        checked = []
        for landmark_id, point in enumerate(points, 1):
            if point is None:
                checked.append(None)
                continue
            if pilot and landmark_id not in ANTERIOR_IDS:
                raise ValueError(f"{path} has a label for non-anterior landmark {landmark_id}.")
            x, y = map(float, point)
            if not (0 <= x < width and 0 <= y < height):
                raise ValueError(f"Landmark {landmark_id} is outside {path}.")
            checked.append((x, y))
        if all(point is None for point in checked):
            raise ValueError(f"{path} has no labelled points.")
        samples.append(Sample(row["image"], path, (width, height), checked, subject_id))
    return samples


def check_participant_splits(splits):
    subjects = {}
    images = set()
    for split, samples in splits.items():
        for sample in samples:
            prior_split = subjects.setdefault(sample.subject_id, split)
            if prior_split != split:
                raise ValueError(f"Participant {sample.subject_id} occurs in {prior_split} and {split}.")
            if sample.path in images:
                raise ValueError(f"Image {sample.path} occurs more than once in the splits.")
            images.add(sample.path)

    missing = [
        landmark_id for landmark_id in ANTERIOR_IDS
        if all(sample.points[landmark_id - 1] is None for sample in splits["training"])
    ]
    if missing:
        raise ValueError(f"Training labels missing for anterior landmark IDs {missing}.")
    return len(subjects)


def open_image(path):
    with Image.open(path) as image:
        return image.convert("RGB")


def image_tensor(image):
    array = np.asarray(image.resize((256, 256))).copy()
    return torch.from_numpy(array).permute(2, 0, 1).float() / 255.0


def heatmap_targets(points, size):
    width, height = size
    targets = torch.zeros(20, HEATMAP_SIZE, HEATMAP_SIZE)
    mask = torch.zeros(20)
    for channel, point in enumerate(points):
        if point is None:
            continue
        x, y = point
        hx = x * (HEATMAP_SIZE - 1) / max(width - 1, 1)
        hy = y * (HEATMAP_SIZE - 1) / max(height - 1, 1)
        targets[channel] = torch.exp(
            -((GRID_X - hx) ** 2 + (GRID_Y - hy) ** 2) / (2 * 1.5**2)
        )
        mask[channel] = 1
    return targets, mask


def summarize(results, split):
    by_landmark = defaultdict(list)
    by_subject = defaultdict(list)
    errors = []
    for row in results:
        for point in row["labelled_point_predictions"]:
            error = point[f"{split}_pixel_error"]
            errors.append(error)
            by_landmark[point["id"]].append(error)
            by_subject[row["subject_id"]].append(error)

    def stats(values):
        return {
            "count": len(values),
            "mean_pixel_error": float(np.mean(values)) if values else None,
            "median_pixel_error": float(np.median(values)) if values else None,
        }

    return {
        "images": len(results),
        "participants": len(by_subject),
        "overall": stats(errors),
        "mean_participant_pixel_error": float(np.mean([np.mean(v) for v in by_subject.values()])),
        "per_landmark": {landmark_id: stats(by_landmark[landmark_id]) for landmark_id in ANTERIOR_IDS},
        "per_participant": {subject_id: stats(values) for subject_id, values in by_subject.items()},
    }


def evaluate(model, device, samples, output, split, pilot):
    results = []

    with torch.no_grad():
        for index, sample in enumerate(samples):
            original = open_image(sample.path)
            image = image_tensor(original)
            heatmaps = model(
                image.unsqueeze(0).to(device)
            )[0].cpu()

            overlay = original.copy()
            draw = ImageDraw.Draw(overlay)
            predictions = []

            for point in decode_heatmaps(heatmaps):
                landmark_id = point["id"]
                target = sample.points[landmark_id - 1]

                # Only report channels supervised in this image.
                if target is None:
                    continue

                x = point["x"] * (original.width - 1) / (HEATMAP_SIZE - 1)
                y = point["y"] * (original.height - 1) / (HEATMAP_SIZE - 1)
                tx, ty = target
                error = float(np.hypot(x - tx, y - ty))

                predictions.append(
                    {
                        "id": landmark_id,
                        "x": x,
                        "y": y,
                        "peak_score": point["confidence"],
                        "target": [tx, ty],
                        f"{split}_pixel_error": error,
                    }
                )

                # Red: prediction. Green: annotation.
                draw.ellipse(
                    (x - 3, y - 3, x + 3, y + 3),
                    fill="red",
                )
                draw.text(
                    (x + 4, y),
                    str(landmark_id),
                    fill="red",
                )
                draw.ellipse(
                    (tx - 4, ty - 4, tx + 4, ty + 4),
                    outline="lime",
                    width=1,
                )

                if not pilot:
                    print(
                        f"Image {index}, landmark {landmark_id}: "
                        f"{split} error = {error:.2f} pixels"
                    )

            overlay.save(
                output / f"{split}_overlay_{index:03d}.png"
            )
            results.append(
                {
                    "image": sample.image,
                    **({"subject_id": sample.subject_id} if pilot else {}),
                    "labelled_point_predictions": predictions,
                }
            )

    output_json = output / f"{split}_predictions.json"
    output_json.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("annotations", type=Path, help="Training or reference manifest.")
    parser.add_argument("--validation", type=Path, help="Manifest of separate validation participants.")
    parser.add_argument("--test", type=Path, help="Manifest of separate test participants.")
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--output", type=Path, default=Path("results/anterior_debug"))
    args = parser.parse_args()
    if args.steps < 1:
        parser.error("--steps must be positive")
    if args.test and not args.validation:
        parser.error("--test requires --validation")
    torch.manual_seed(7)
    torch.set_num_threads(2)

    pilot = args.validation is not None
    try:
        train_samples = load_samples(args.annotations, pilot)
        splits = {"training": train_samples}
        if pilot:
            splits["validation"] = load_samples(args.validation, pilot)
            if args.test:
                splits["test"] = load_samples(args.test, pilot)
            participants = check_participant_splits(splits)
            print(f"Pilot data: {participants} distinct participants across {len(splits)} splits.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )
    print(f"Device: {device}", flush=True)

    model = KneeLandmarkModel().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)

    model.train()

    rng = torch.Generator().manual_seed(7)
    indices = list(range(len(train_samples)))
    for step in range(args.steps):
        offset = step % len(indices)
        if pilot and offset == 0:
            indices = torch.randperm(len(train_samples), generator=rng).tolist()
        index = indices[offset]
        sample = train_samples[index]
        image = image_tensor(open_image(sample.path))
        targets, mask = heatmap_targets(sample.points, sample.size)

        image = image.unsqueeze(0).to(device)
        targets = targets.to(device)
        mask = mask[:, None, None].to(device)

        predictions = model(image)[0]

        # Ignore unlabelled channels and emphasize target peaks.
        squared_error = (predictions - targets) ** 2
        weighted_error = squared_error * (1 + 20 * targets)
        loss = (
            (weighted_error * mask).sum()
            / (mask.sum() * HEATMAP_SIZE**2)
        )

        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

        if step % 50 == 0 or step == args.steps - 1:
            print(
                f"step={step + 1} "
                f"image={index} "
                f"loss={loss.item():.6f}",
                flush=True,
            )


    args.output.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": model.state_dict(),
            "purpose": "Anterior participant pilot" if pilot else "Training-image debugging only",
            "coordinate_convention": "align corners",
            "seed": 7,
            "steps": args.steps,
        },
        args.output / ("anterior_model.pt" if pilot else "debug_model.pt"),
    )

    model.eval()
    summaries = {}
    for split, samples in splits.items():
        predictions = evaluate(model, device, samples, args.output, split, pilot)
        if pilot:
            summaries[split] = summarize(predictions, split)
            mean_error = summaries[split]["overall"]["mean_pixel_error"]
            print(f"{split} mean pixel error: {mean_error:.2f}")
    if pilot:
        (args.output / "metrics.json").write_text(
            json.dumps(summaries, indent=2), encoding="utf-8"
        )
    else:
        print("These are training-image results, not test accuracy.")
    print(f"Results saved to: {args.output.resolve()}")
    print("Peak scores are not calibrated probabilities.")


if __name__ == "__main__":
    main()
