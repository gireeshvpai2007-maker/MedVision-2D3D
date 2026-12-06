# Anterior knee landmark participant pilot

The anterior reference indicates landmark IDs **1–12**. The model retains 20
channels for the shared schema in [landmarks.yaml](../../config/landmarks.yaml).
For anterior frames, set positions 13–20 to `null` and use `null` for any
anterior landmark that is occluded or too ambiguous to place. A missing label
is masked out of training and evaluation.

## Prepare the data

1. Collect frames from 10–15 participants under the study's approved data
   handling procedures. Give each participant a consistent pseudonymous ID.
   Sample a range of knee shapes, body proportions, walking phases and
   appearances. Use a consistent anterior knee crop and label in its pixel
   coordinates. Keep the crop origin if predictions need to map back to the
   full video frame.
2. Set aside entire participants before fitting, including all their sessions
   and recordings. For a 15-person pilot, a starting allocation is 10 train,
   2 validation and 3 test. Confirm with the supervisor if 10–15 is intended
   as the number of training participants alone, since that would require
   additional held-out participants.
3. Use the annotated anterior panel to define each label's placement and
   review ambiguous or hard-to-see points with the project expert. Use
   unmarked camera frames as model input.
4. Store images and manifests together under the ignored
   `data/processed/anterior_pilot/` directory or approved local storage.
   A manifest is a JSON list. Each row has `subject_id`, `image` (relative to
   the manifest directory) and `points` (20 slots in canonical order).
   Slot 1 is index 0. Each populated slot is `[x, y]` in source image pixels.

## Run and evaluate

With PyTorch, NumPy and Pillow installed, start with training and validation.
This example uses a 2,000-step initial budget. Check how many training frames
that budget covers.

```text
python tools/train_landmarks.py data/processed/anterior_pilot/train.json --validation data/processed/anterior_pilot/val.json --steps 2000 --output experiments/landmark-detection/outputs/anterior_validation
```

Review `metrics.json` for sample counts, mean and median error by landmark,
and mean and median error by participant. A count of zero means there was no
label for that ID in that split. Review the overlays for systematic misses.
The participant-average metric weights each participant equally even when
they contribute different numbers of labelled points. Pixel errors are most
comparable across similarly sized crops.

After choosing the training settings using validation, repeat with those
settings and add `--test data/processed/anterior_pilot/test.json` and a separate
output directory. Keep the test subjects out of any later tuning based on
these results. Save settings and de-identified aggregate results with the
experiment record.

## How the heatmaps locate each point

The trainer resizes a crop to 256 × 256. The CNN outputs a stack of
20 heatmaps, each 32 × 32. A labelled point's pixel coordinates are
scaled into its corresponding heatmap, where a Gaussian centred at the
label becomes the training target. The loss emphasizes the region near
that Gaussian and ignores missing labels. At evaluation, the highest
cell in each labelled channel is mapped back to the crop's pixels. The
peak score is a raw model output.

The landmark ID stays the same across people, but the peak can move for
each image. The convolutional model can learn visual cues and their spatial
relationships, such as the outline of the kneecap and its relation to the
tendon. It needs training examples that show how those cues vary with
body shape, crop scale and knee flexion. A small pilot gives initial
held-out evidence. The 32 × 32 output grid limits precision, and points
that are visually ambiguous may require improved capture or manual review.

The Gaussian target approach is described in
[Simple Baselines for Human Pose Estimation and Tracking](https://openaccess.thecvf.com/content_ECCV_2018/papers/Bin_Xiao_Simple_Baselines_for_ECCV_2018_paper.pdf).
