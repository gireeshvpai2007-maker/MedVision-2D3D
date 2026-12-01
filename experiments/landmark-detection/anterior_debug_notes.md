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