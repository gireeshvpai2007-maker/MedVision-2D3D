"""Align four local recordings to front frames. Positive offsets mean later starts.

python tools/multiview_video.py front.mp4 rear.mp4 left.mp4 right.mp4 --output run.jsonl
Add --offset-ms 10 -5 0 for measured rear/left/right start offsets.
Add --checkpoint model.pt --mask mask.png [--roi X Y W H] for front inference.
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


def run(args):
    paths = [getattr(args, v) for v in VIEWS]
    if len({p.resolve() for p in paths}) != 4:
        raise ValueError("Supply four distinct recordings")
    if args.output.exists():
        raise ValueError("Choose a new output path")
    if not all(map(math.isfinite, [args.tolerance_ms, *args.offset_ms])) or args.tolerance_ms < 0:
        raise ValueError("Use finite offsets and a finite nonnegative tolerance")
    if bool(args.mask) != bool(args.checkpoint) or (args.roi and not args.mask):
        raise ValueError("Front inference requires both checkpoint and mask")
    if args.roi and (min(args.roi[:2]) < 0 or min(args.roi[2:]) < 1):
        raise ValueError("Invalid ROI")
    with ExitStack() as stack:
        videos = [stack.enter_context(av.open(str(p))) for p in paths]
        front = frames(videos[0])
        if args.checkpoint:
            from predict_anterior_video import load_mask, load_model, video_predictions
            front = video_predictions(videos[0], load_model(args.checkpoint),
                                      load_mask(args.mask), args.roi)
        others = {v: Matcher(frames(c), offset) for v, c, offset in
                  zip(VIEWS[1:], videos[1:], args.offset_ms)}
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
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--roi", type=int, nargs=4)
    try:
        run(parser.parse_args())
    except (ValueError, OSError, RuntimeError, av.FFmpegError, KeyError) as exc:
        parser.error(str(exc))
