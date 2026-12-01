import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "models" / "knee_landmark"))

from model import KneeLandmarkModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("annotations", type=Path)
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results/anterior_debug"),
    )
    args = parser.parse_args()

    if args.steps < 1:
        parser.error("--steps must be positive")

    torch.manual_seed(7)
    torch.set_num_threads(2)

    rows = json.loads(args.annotations.read_text(encoding="utf-8"))
    if not rows:
        raise ValueError("Annotation file contains no images.")

    samples = []
    yy, xx = torch.meshgrid(
        torch.arange(32),
        torch.arange(32),
        indexing="ij",
    )

    for row in rows:
        image_path = args.annotations.parent / row["image"]
        original = Image.open(image_path).convert("RGB")
        width, height = original.size
        points = row["points"]

        if len(points) != 20:
            raise ValueError("Each image must have exactly 20 entries.")

        targets = torch.zeros(20, 32, 32)
        mask = torch.zeros(20)

        for index, point in enumerate(points):
            if point is None:
                continue

            x, y = map(float, point)
            if not (0 <= x < width and 0 <= y < height):
                raise ValueError(
                    f"Landmark {index + 1} is outside {image_path}"
                )

            # Map original-image pixels to heatmap coordinates.
            hx = x * 31 / max(width - 1, 1)
            hy = y * 31 / max(height - 1, 1)

            targets[index] = torch.exp(
                -((xx - hx) ** 2 + (yy - hy) ** 2)
                / (2 * 1.5**2)
            )
            mask[index] = 1

        if mask.sum() == 0:
            raise ValueError(
                f"{image_path} has no labelled points. "
                "Use anterior_debug.json for the first experiment."
            )

        resized = original.resize((256, 256))
        array = np.asarray(resized).copy()
        tensor = (
            torch.from_numpy(array)
            .permute(2, 0, 1)
            .float()
            / 255.0
        )

        samples.append((tensor, targets, mask, original, row))

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )
    print(f"Device: {device}", flush=True)

    model = KneeLandmarkModel().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)

    model.train()

    for step in range(args.steps):
        index = step % len(samples)
        image, targets, mask, _, _ = samples[index]

        image = image.unsqueeze(0).to(device)
        targets = targets.to(device)
        mask = mask[:, None, None].to(device)

        predictions = model(image)[0]

        # Ignore unlabelled channels and emphasize target peaks.
        squared_error = (predictions - targets) ** 2
        weighted_error = squared_error * (1 + 20 * targets)
        loss = (
            (weighted_error * mask).sum()
            / (mask.sum() * 32 * 32)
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
            "purpose": "Training-image debugging only",
            "coordinate_convention": "align corners",
            "seed": 7,
        },
        args.output / "debug_model.pt",
    )

    model.eval()
    results = []

    with torch.no_grad():
        for index, sample in enumerate(samples):
            image, _, _, original, row = sample
            heatmaps = model(
                image.unsqueeze(0).to(device)
            )[0].cpu()

            overlay = original.copy()
            draw = ImageDraw.Draw(overlay)
            predictions = []

            for channel, heatmap in enumerate(heatmaps):
                target = row["points"][channel]

                # Only report channels supervised in this image.
                if target is None:
                    continue

                peak_index = int(heatmap.argmax().item())
                hx = peak_index % 32
                hy = peak_index // 32

                x = hx * (original.width - 1) / 31
                y = hy * (original.height - 1) / 31

                tx, ty = map(float, target)
                error = float(np.hypot(x - tx, y - ty))

                predictions.append(
                    {
                        "id": channel + 1,
                        "x": x,
                        "y": y,
                        "peak_score": float(heatmap.max()),
                        "target": [tx, ty],
                        "training_pixel_error": error,
                    }
                )

                # Red: prediction. Green: annotation.
                draw.ellipse(
                    (x - 3, y - 3, x + 3, y + 3),
                    fill="red",
                )
                draw.text(
                    (x + 4, y),
                    str(channel + 1),
                    fill="red",
                )
                draw.ellipse(
                    (tx - 4, ty - 4, tx + 4, ty + 4),
                    outline="lime",
                    width=1,
                )

                print(
                    f"Image {index}, landmark {channel + 1}: "
                    f"training error = {error:.2f} pixels"
                )

            overlay.save(
                args.output / f"training_overlay_{index:03d}.png"
            )
            results.append(
                {
                    "image": row["image"],
                    "labelled_point_predictions": predictions,
                }
            )

    output_json = args.output / "training_predictions.json"
    output_json.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    print(f"Results saved to: {args.output.resolve()}")
    print("These are training-image results, not test accuracy.")
    print("Peak scores are not calibrated probabilities.")


if __name__ == "__main__":
    main()