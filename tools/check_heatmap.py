import copy
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/models/knee_landmark"))

from model import KneeLandmarkModel

torch.set_num_threads(2)

checkpoint = torch.load(
    ROOT / "results/anterior_debug_2000/debug_model.pt",
    map_location="cpu",
    weights_only=True,
)

image = Image.open(
    ROOT / "data/processed/reference/anterior.png"
).convert("RGB")

array = np.asarray(image.resize((256, 256))).copy()
tensor = (
    torch.from_numpy(array)
    .permute(2, 0, 1)
    .float()
    .unsqueeze(0)
    / 255.0
)

base_model = KneeLandmarkModel()
base_model.load_state_dict(checkpoint["state_dict"])

for mode in ("eval", "train"):
    # Separate copies prevent BatchNorm updates affecting the comparison.
    model = copy.deepcopy(base_model)
    model.train(mode == "train")

    with torch.no_grad():
        heatmap = model(tensor)[0, 0]

    index = int(heatmap.argmax())
    row, col = divmod(index, heatmap.shape[1])

    x = col * (image.width - 1) / 31
    y = row * (image.height - 1) / 31
    error = np.hypot(x - 77, y - 127)

    print(f"\nMode: {mode}")
    print(f"Peak: column={col}, row={row}")
    print(f"Coordinates: ({x:.2f}, {y:.2f})")
    print(f"Error: {error:.2f} pixels")
    print(f"Score at predicted peak: {heatmap[row, col]:.6f}")
    print(f"Score at target grid cell [15,14]: {heatmap[15, 14]:.6f}")
    print("Local heatmap, rows 13–16 and columns 12–15:")
    print(heatmap[13:17, 12:16])
    print("Peak neighbourhood at higher precision:")
    for r, c in [(14, 14), (15, 13), (15, 14)]:
        print(
            f"row={r}, col={c}: "
            f"{heatmap[r, c].item():.12f}"
        )

    maximum = heatmap.max()
    print(
        "Cells exactly equal to the maximum:",
        torch.nonzero(heatmap == maximum).tolist(),
    )
    with torch.no_grad():
        features = model.features(tensor)

        # Values immediately before and after the head's ReLU.
        before_relu = model.heatmap_head[0](features)
        after_relu = model.heatmap_head[1](before_relu)

        final_layer = model.heatmap_head[2]

        print(
            "Landmark 1 output bias:",
            f"{final_layer.bias[0].item():.12f}",
        )

        for r, c in [(14, 14), (15, 13), (15, 14)]:
            values = after_relu[0, :, r, c]
            active = int((values > 0).sum().item())

            print(
                f"row={r}, col={c}: "
                f"active head channels={active}/128, "
                f"largest pre-ReLU value="
                f"{before_relu[0, :, r, c].max().item():.9f}"
            )