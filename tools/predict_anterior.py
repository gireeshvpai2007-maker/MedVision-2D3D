"""Predict IDs 1–12 on a knee crop, using an aligned white-on-black region mask."""
import argparse
import json
from pathlib import Path

from PIL import Image


def reject_outside_region(peaks, heatmap_size, mask):
    """Map raw peaks to crop pixels. Rejected IDs have no coordinates."""
    grid_width, grid_height = heatmap_size
    results = []
    for peak in peaks:
        x = round(peak["x"] * (mask.width - 1) / (grid_width - 1))
        y = round(peak["y"] * (mask.height - 1) / (grid_height - 1))
        inside = mask.getpixel((x, y)) != 0
        results.append({
            "id": peak["id"],
            "status": "candidate" if inside else "undetected",
            "point": [x, y] if inside else None,
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("crop", type=Path)
    parser.add_argument("mask", type=Path, help="Same dimensions as the crop. White marks the visible region.")
    args = parser.parse_args()
    from train_landmarks import KneeLandmarkModel, decode_heatmaps, image_tensor, open_image
    import torch

    crop = open_image(args.crop)
    with Image.open(args.mask) as source:
        mask = source.convert("L")
    if mask.size != crop.size or any(value not in (0, 255) for _, value in mask.getcolors()):
        parser.error("Use a binary (0/255) mask aligned with the input crop.")
    model = KneeLandmarkModel()
    model.load_state_dict(torch.load(args.checkpoint, map_location="cpu", weights_only=True)["state_dict"])
    model.eval()
    with torch.inference_mode():
        maps = model(image_tensor(crop).unsqueeze(0))[0][:12]
    peaks = decode_heatmaps(maps)
    results = reject_outside_region(peaks, (maps.shape[2], maps.shape[1]), mask)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
