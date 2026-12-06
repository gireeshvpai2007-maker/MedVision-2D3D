# Supervisor Meetings

## 2026-08-15 — Initial Research Discussion

### Status

The supervisor will provide the complete research problem, resources, and project details on Monday.

### Current understanding

- Research direction: medical-imaging-based 2D-to-3D reconstruction / related 2D/3D methods.
- Current literature focus: knee and lower-limb reconstruction.
- CSE contribution is expected to involve algorithm development.
- Literature review and related papers are being studied before implementation.

### Pending clarification

- Exact anatomical structure
- Exact imaging modality
- Dataset and data-access conditions
- Ground-truth 3D representation
- Reconstruction vs. registration objective
- Required algorithmic contribution
- Baseline methods
- Evaluation metrics
- Publication / target venue requirements

### Action before next meeting

- Continue reading the core papers.
- Maintain the literature matrix.
- Do not commit patient data or unpublished research material.
- Do not begin the final algorithm implementation until the research problem is confirmed.

## 2026-08-17 — Task and Approach Clarification

### Assigned Initial Task

The initial CSE/AI component focuses on developing a model to identify and track standardized knee landmarks from 2D video.

### Experimental Setup

The intended setup consists of four camera views:

- Front
- Rear
- Left side
- Right side

The cameras observe the subject while walking through the experimental setup.

### Landmark Representation

The knee landmarks will initially be represented using the numbered points provided in the reference image.

The anatomical names of the numbered landmarks are not yet finalized and will be confirmed with the supervisor / orthopedic expert.

The same landmark numbering should be maintained consistently across the four camera views wherever the landmark is visible.

### Initial Model Objective

For each frame of the 2D video, the model should identify the predefined knee landmarks and determine their 2D image coordinates.

The expected output for each detected landmark is:

- Landmark ID
- X coordinate
- Y coordinate
- Confidence score

The landmarks should then be tracked across consecutive frames.

### Initial Pipeline

```text
Four-Camera 2D Video
        ↓
Frame Extraction
        ↓
Knee Landmark Detection
        ↓
2D Landmark Coordinates
        ↓
Temporal Tracking
        ↓
Multi-View Landmark Data
```

### Future Direction

After establishing reliable 2D landmark detection and tracking, the project is expected to progress toward:

- Multi-view landmark correspondence
- 3D reconstruction
- Biomechanical analysis
- Identification of abnormal movement patterns
- Clinical interpretation using expert-labelled data

The later stages are expected to use data and clinical knowledge provided by orthopedic experts.

### Current Scope Boundary

The current task is limited to knee landmark detection and tracking.

The model is not currently being developed to directly diagnose ACL injury or classify specific knee conditions.

### Immediate Next Steps

- Finalize the numbered landmark schema.
- Obtain and inspect the project dataset.
- Determine the annotation format and available landmark labels.
- Inspect the four camera views and video characteristics.
- Establish the baseline landmark detection approach.
- Evaluate the initial landmark detection before progressing to tracking and multi-view reconstruction.

## 2026-08-20 — Research Meeting: Dynamic Camera/Rover Direction

### Meeting Outcome

The research team discussed extending the experimental setup with a rover-based camera platform. The purpose is to support smoother camera movement and maintain useful camera observation while a subject moves through the capture area.

### Proposed Hardware Direction

- Develop a rover/platform capable of controlled sideways camera movement.
- Use the camera platform to follow the subject's motion and maintain an appropriate viewpoint.
- Treat the rover as a hardware extension of the existing computer-vision pipeline rather than replacing the landmark-detection objective.
- Begin with a controllable proof of concept before attempting a fully autonomous tracking system.

### Updated High-Level System Direction

```text
Moving Subject
      ↓
Dynamic Camera Platform
      ↓
Multi-View Video Capture
      ↓
20-Point Knee Landmark Detection
      ↓
Temporal Tracking
      ↓
Multi-View Analysis
      ↓
Future 3D Reconstruction
```

### Patent / Research Documentation Note

Kanthi Mam is preparing a patent application based on the research approach document submitted by the team. The approach documentation therefore needs to describe the process, stages, inputs, outputs, and transitions more clearly and in greater depth for the research/patent workflow.

Detailed unpublished implementation specifics, sensitive algorithmic details, restricted data, and patent-sensitive material should remain outside this public repository until the research team authorizes their release.

### Industrial Guidance

The team is receiving industrial guidance from Abhishek Rhisheekesan on the project direction and development process.

### Current Development Priority

The immediate CSE priority remains the 20-landmark knee detection and tracking pipeline. The rover/camera movement concept will be treated as a parallel hardware and systems-engineering direction that can be integrated progressively.

## 2026-12-03 — Anterior landmarks and rover progress

### Anterior landmark detection

- Train the first participant pilot using data from 10–15 people.
- Start with the anterior view. Use every landmark indicated in the anterior reference and keep the canonical numbering across views.
- Label each person's frames using the same landmark definitions. Record an unavailable or ambiguous point as missing and review anatomical placement with the research team.

### Rover and pace estimation

Vani and Gireesh will develop the walking-speed estimator. Use timestamped video frames and the previous frame as the reference for each new frame. Begin with a straight-line, line-following rover at a single preset speed. The ESP32 runs the rover and actuates the motors. The Raspberry Pi is the edge processor for speed commands and the eventual feedback loop.

| Order | Demonstration |
| --- | --- |
| 1 | Follow a straight line at a single preset speed. |
| 2 | Capture frames of a walking person on the rover and send them to the host processor for recording and inspection. |
| 3 | Estimate the person's walking speed from consecutive frames. |
| 4 | Compare the estimate with rover motion and adjust the rover speed on the Raspberry Pi through the ESP32. |

The meeting notes say that three steps can be done by the 13th. The table treats those as the first three demonstrations and assumes 13 December 2026. Confirm that interpretation with the team. Adaptive speed matching and synchronization across all cameras are later stages.

### Gait parameters discussed

| Category | Examples |
| --- | --- |
| Kinetics | Forces exerted, such as ground reaction force. |
| Kinematics | Joint angles and movement, including extension. |
| Spatiotemporal | Walking speed and other measures of distance and time. |

### Proposed edge experiment

1. Start with a fixed camera and a marked walkway. Track a consistent ground-plane position along the walkway, such as the bottom center of the person's bounding box as a first approximation. Use calibration points with measured positions to convert image coordinates to metres. The tracked image point must correspond approximately to the floor plane.
2. For each valid frame, calculate signed along-track speed as the difference between current and previous ground positions divided by the capture timestamp difference. Smooth estimates over a short window. Reset on track loss or a long gap, and skip frames with invalid timestamps.
3. Compare estimated speed with distance divided by elapsed time between walkway marks. Log speed error, frame rate and end-to-end latency on the Raspberry Pi before integrating control.
4. Repeat at a preset rover speed. A rover-mounted camera measures relative motion, so recover the camera's movement using a shared ground reference or measured rover motion before comparing walking speed in metres per second. When both move along the same axis, add signed rover speed to signed relative speed along that axis.
5. When speed matching is tested, have the Pi send bounded speed setpoints to the ESP32. Use measured rover speed if available, and define stop behavior for stale commands or lost tracking. Test on the controlled track before operating alongside a walker.

Background for the calibration experiment is available in the [OpenCV camera pose tutorial](https://docs.opencv.org/5.0/py_tutorials/py_calib3d/py_pose/py_pose.html).
