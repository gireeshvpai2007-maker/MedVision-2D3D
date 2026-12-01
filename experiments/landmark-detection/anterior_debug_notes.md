# Single-landmark anterior reference experiment

Date: 2026-12-01

## Setup
- One image: 176 × 265 pixels.
- Landmark 1 provisional target: [77, 127].
- Other 19 landmarks excluded from the loss.
- Model input: 256 × 256; output: 20 × 32 × 32.
- CPU, Adam, learning rate 0.001, seed 7.
- Heatmap-head activation: ReLU.

## Results
| Steps | Final training loss | Training point error |
|---|---|---|
| 500 | 0.031500 | 16.69 px |
| 2000 | 0.001082 | 8.04 px |

## Diagnosis
The 2000-step prediction was [79.0323, 119.2258].
Three heatmap cells shared the exact maximum: 0.778327405453.
At those cells, all 128 channels after the head ReLU were zero.
The final prediction therefore equalled the output-layer bias.
Both training and evaluation modes selected the same peak.

## Next experiment
Change only the heatmap-head ReLU to LeakyReLU(0.1).
Train from scratch for 2000 steps with the same settings.
Save results separately.

## Limitations
Single-image debugging experiment, not held-out evaluation.
The target is provisional, not expert-validated.
This does not establish detection of all 20 landmarks.

## LeakyReLU comparison — completed

Changed only the heatmap-head activation from ReLU to
LeakyReLU(negative_slope=0.1). Trained from scratch with
the same seed, annotation, optimizer and 2000-step budget.

- Final printed training loss: 0.000001.
- Prediction: [79.032258, 127.741935].
- Target: [77, 127].
- Training point error: 2.163456 pixels.
- Prediction reached the nearest representable heatmap-grid cell.
- The single-point fitting test passed.
- Generalization and the other 19 landmarks remain untested.