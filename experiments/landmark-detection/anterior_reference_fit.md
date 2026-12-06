# Twelve-landmark anterior reference fit

The annotated anterior panel shows IDs 1–12. The shared four-view schema
contains 20 IDs, so the other eight entries remain null in the
[anterior reference manifest](../../data/annotations/anterior_reference.json).

## Annotation provenance

The source is the supervisor's two-panel anterior reference. Panel B
contains the numbered callouts. The model input is the unmarked panel A
crop used for the one-point experiment, 176 × 265 pixels. The local copy
is named `data/processed/reference/anterior.png`.

I transferred the knee-side endpoints of the leader lines and the centre
of callout 6 from panel B into the clean crop. The transfer used an
axis-aligned scale and translation fitted from image intensity alignment
on the two panels, followed by a visual overlay check. These locations are
provisional and require expert review. ID 1 is [66, 131] in this manifest.
The earlier one-point debug manifest preserves its independently selected
[77, 127] target, so point 1 errors from the two runs use different targets.

## Reproduce

```text
python tools/train_landmarks.py data/annotations/anterior_reference.json --steps 2000 --output experiments/landmark-detection/outputs/anterior_reference_fit
```

The run uses the existing LeakyReLU heatmap head, weighted masked loss,
Adam with learning rate 0.001, seed 7, and a 32 × 32 heatmap per landmark.
It checks whether the network can fit all anterior points on one image.
The [participant pilot](anterior_participant_pilot.md) specifies how to
measure generalization on unseen participants.

## Verified result

After 2,000 steps on the single reference crop, all 12 predictions landed
on the nearest representable heatmap cell to their provisional labels.
Mean training error was 2.71 pixels, median 2.97 pixels and maximum 4.13
pixels on the original crop. Reloading the saved checkpoint reproduced all
12 coordinates. Accuracy on other people remains unmeasured.
