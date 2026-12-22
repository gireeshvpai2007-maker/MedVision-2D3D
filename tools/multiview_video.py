"""Align four local recordings to front frames. Positive offsets mean later starts.

python tools/multiview_video.py front.mp4 rear.mp4 left.mp4 right.mp4 --output run.jsonl
Add --offset-ms 10 -5 0 for measured rear/left/right start offsets.
Add --checkpoint model.pt --mask mask.png [--roi X Y W H] for front inference.
For shared experimental inference use --checkpoint model.pt --views views.json
instead of --mask. Supply front, rear, left and right keys, each with
{"mask":"relative/path.png","roi":[x,y,width,height]} (roi optional).
All views use the anterior decoder (IDs 1-12 only). Validate independently.
Zero offsets assume simultaneous starts. Matches may repeat at lower frame rates.
"""
import argparse
import json
import math
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile

import av

VIEWS = ("front", "rear", "left", "right")


def frames(container):
    if not container.streams.video:
        raise ValueError("Missing video stream")
    start = previous = None
    for index, frame in enumerate(container.decode(video=0)):
        if frame.pts is None or frame.time_base is None:
            raise ValueError("Missing presentation timestamp")
        t = frame.pts * frame.time_base
        if previous is not None and t < previous:
            raise ValueError("Out-of-order timestamp")
        previous = t
        if start is None:
            start = t
        yield dict(frame_index=index, timestamp_ms=round(float(t-start)*1000, 3),
                   width=frame.width, height=frame.height)
    if start is None:
        raise ValueError("Empty recording")


class Matcher:
    def __init__(self, rows, offset):
        self.rows = iter(rows)
        self.offset = offset
        self.before = None
        self.after = next(self.rows)

    def match(self, time, tolerance):
        target = time - self.offset
        while self.after and self.after["timestamp_ms"] < target:
            self.before = self.after
            self.after = next(self.rows, None)
        row = min((r for r in (self.before, self.after) if r),
                  key=lambda r: abs(r["timestamp_ms"] - target))
        delta = round(row["timestamp_ms"] - target, 3)
        if abs(delta) <= tolerance:
            return dict(row, delta_ms=delta)
        return None


def shared_streams(videos, checkpoint, config):
    from predict_anterior_video import load_mask, load_model, video_predictions
    settings = json.loads(config.read_text(encoding="utf8"))
    if not isinstance(settings, dict) or set(settings) != set(VIEWS):
        raise ValueError("Specify front, rear, left and right in the views file")
    model = load_model(checkpoint)
    streams = []
    for view, video in zip(VIEWS, videos):
        entry = settings[view]
        if not isinstance(entry, dict) or not isinstance(entry.get("mask"), str):
            raise ValueError(f"Missing mask for {view}")
        roi = entry.get("roi")
        if roi is not None and (not isinstance(roi, list) or len(roi) != 4
                                or any(type(n) is not int for n in roi)
                                or min(roi[:2]) < 0 or min(roi[2:]) < 1):
            raise ValueError(f"Invalid ROI for {view}")
        mask = load_mask(config.parent / entry["mask"])
        streams.append(video_predictions(video, model, mask, roi))
    return streams


def run(args):
    paths = [getattr(args, v) for v in VIEWS]
    if len({p.resolve() for p in paths}) != 4:
        raise ValueError("Supply four distinct recordings")
    if args.output.exists():
        raise ValueError("Choose a new output path")
    if not all(map(math.isfinite, [args.tolerance_ms, *args.offset_ms])) or args.tolerance_ms < 0:
        raise ValueError("Use finite offsets and a finite nonnegative tolerance")
    if args.views and (not args.checkpoint or args.mask or args.roi):
        raise ValueError("--views requires --checkpoint and per-view masks/ROIs only")
    if not args.views and bool(args.mask) != bool(args.checkpoint) or (args.roi and not args.mask):
        raise ValueError("Front inference requires both checkpoint and mask")
    if args.roi and (min(args.roi[:2]) < 0 or min(args.roi[2:]) < 1):
        raise ValueError("Invalid ROI")
    with ExitStack() as stack:
        videos = [stack.enter_context(av.open(str(p))) for p in paths]
        front = frames(videos[0])
        side = list(map(frames, videos[1:]))
        if args.views:
            front, *side = shared_streams(videos, args.checkpoint, args.views)
        elif args.checkpoint:
            from predict_anterior_video import load_mask, load_model, video_predictions
            front = video_predictions(videos[0], load_model(args.checkpoint),
                                      load_mask(args.mask), args.roi)
        others = {v: Matcher(c, offset) for v, c, offset in
                  zip(VIEWS[1:], side, args.offset_ms)}
        missing = dict.fromkeys(others, 0)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        tmp = NamedTemporaryFile("w", dir=args.output.parent, delete=False, encoding="utf8")
        path = Path(tmp.name)
        stack.callback(path.unlink, missing_ok=True)
        with tmp:
            for count, row in enumerate(front, 1):
                time = row["timestamp_ms"]
                group = {"front": row}
                for name, matcher in others.items():
                    group[name] = matcher.match(time, args.tolerance_ms)
                    missing[name] += group[name] is None
                if args.views:
                    for view, record in group.items():
                        if record is not None:
                            record["decoder"] = "anterior_ids_1_12"
                            record["experimental_cross_view"] = view != "front"
                print(json.dumps(dict(timestamp_ms=time, views=group), allow_nan=False), file=tmp)
        # Publish only complete output without overwriting a concurrent run.
        args.output.hardlink_to(path)
        print(count, "front frames. Unmatched:", missing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for view in VIEWS:
        parser.add_argument(view, type=Path)
    parser.add_argument("--offset-ms", type=float, nargs=3, default=[0]*3)
    parser.add_argument("--tolerance-ms", type=float, default=20)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--views", type=Path)
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--roi", type=int, nargs=4)
    try:
        run(parser.parse_args())
    except (ValueError, OSError, RuntimeError, av.FFmpegError, KeyError) as exc:
        parser.error(str(exc))

