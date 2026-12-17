"""Click anterior landmarks on selected video frames and save evaluation labels."""

import argparse
import json
import tkinter as tk
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import messagebox, ttk

import av
from PIL import Image, ImageTk

from evaluate_anterior_video import ANTERIOR_IDS, index_frames


def load_frames(video, indices, roi):
    images = {}
    with av.open(str(video)) as container:
        if not container.streams.video:
            raise ValueError("The input has no video stream.")
        for index, frame in enumerate(container.decode(video=0)):
            if index not in indices:
                continue
            image = frame.to_image()
            x, y, width, height = roi or (0, 0, image.width, image.height)
            if x + width > image.width or y + height > image.height:
                raise ValueError(f"The crop extends outside frame {index}.")
            images[index] = image.crop((x, y, x + width, y + height))
            if len(images) == len(indices):
                return images
    raise ValueError(f"Video frames not found: {sorted(indices - images.keys())}.")


def full_frame_point(x, y, displayed_size, crop_size, origin):
    width, height = displayed_size
    crop_width, crop_height = crop_size
    return [
        origin[0] + min(crop_width - 1, int((x + 0.5) * crop_width / width)),
        origin[1] + min(crop_height - 1, int((y + 0.5) * crop_height / height)),
    ]


def save_labels(output, rows):
    output.parent.mkdir(parents=True, exist_ok=True)
    handle = NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    temporary_path = Path(handle.name)
    try:
        with handle:
            json.dump([rows[index] for index in sorted(rows)], handle, indent=2)
            handle.write("\n")
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)


def label_video(root, images, rows, output, origin):
    root.title("MedVision anterior video labels")
    root.columnconfigure(0, weight=1)
    frame_index = tk.IntVar(value=min(images))
    landmark_id = tk.IntVar(value=1)
    status = tk.StringVar(value="Select a landmark ID, then click its location. Use the same knee in every frame.")
    panel = ttk.Frame(root, padding=10)
    panel.grid(row=0, column=0, sticky="ew")
    ttk.Label(panel, text="Frame").pack(side="left")
    frame_choice = ttk.Combobox(panel, values=list(images), textvariable=frame_index, state="readonly", width=6)
    frame_choice.pack(side="left", padx=(4, 12))
    ttk.Label(panel, text="Landmark ID").pack(side="left")
    ttk.Combobox(panel, values=list(ANTERIOR_IDS), textvariable=landmark_id, state="readonly", width=5).pack(side="left", padx=4)
    canvas = tk.Canvas(root, highlightthickness=0, cursor="crosshair", background="#151515")
    canvas.grid(row=1, column=0, padx=10)
    ttk.Label(root, textvariable=status, padding=10, wraplength=650).grid(row=2, column=0, sticky="w")

    display_images = {}
    max_size = (max(1, root.winfo_screenwidth() - 100), max(1, root.winfo_screenheight() - 180))
    for index, image in images.items():
        preview = image.copy()
        preview.thumbnail(max_size, Image.Resampling.LANCZOS)
        display_images[index] = ImageTk.PhotoImage(preview)

    def draw():
        index = frame_index.get()
        preview = display_images[index]
        width, height = preview.width(), preview.height()
        crop_width, crop_height = images[index].size
        canvas.configure(width=width, height=height)
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=preview)
        for point_id, point in enumerate(rows[index]["points"][:12], start=1):
            if point is None:
                continue
            x = (point[0] - origin[0] + 0.5) * width / crop_width
            y = (point[1] - origin[1] + 0.5) * height / crop_height
            canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill="#ffdc40", outline="black")
            canvas.create_text(x + 6, y - 5, anchor="sw", text=str(point_id), fill="#ffdc40", font=("TkDefaultFont", 11, "bold"))

    def set_point(point):
        index = frame_index.get()
        current = landmark_id.get()
        rows[index]["points"][current - 1] = point
        landmark_id.set(min(current + 1, 12))
        status.set(f"Changed landmark {current} on frame {index}. Click Save labels to save your work.")
        draw()

    def click(event):
        index = frame_index.get()
        preview = display_images[index]
        size = (preview.width(), preview.height())
        if 0 <= event.x < size[0] and 0 <= event.y < size[1]:
            set_point(full_frame_point(event.x, event.y, size, images[index].size, origin))

    def change_frame(_):
        landmark_id.set(1)
        draw()

    def save():
        try:
            save_labels(output, rows)
        except OSError as error:
            messagebox.showerror("Could not save labels", str(error), parent=root)
        else:
            status.set(f"Saved {output}")

    ttk.Button(panel, text="Clear point", command=lambda: set_point(None)).pack(side="left", padx=4)
    ttk.Button(panel, text="Save labels", command=save).pack(side="left", padx=4)
    frame_choice.bind("<<ComboboxSelected>>", change_frame)
    canvas.bind("<Button-1>", click)
    draw()
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--frames", type=int, nargs="+", required=True, help="Zero-based frame indices.")
    parser.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    parser.add_argument("--output", type=Path, required=True, help="New or existing labels JSON for this video.")
    args = parser.parse_args()
    if min(args.frames) < 0 or len(set(args.frames)) != len(args.frames):
        parser.error("Frame indices must be nonnegative and unique.")
    if args.roi and (min(args.roi[:2]) < 0 or min(args.roi[2:]) < 1):
        parser.error("--roi requires nonnegative X and Y and positive WIDTH and HEIGHT.")
    if args.output.resolve() == args.video.resolve():
        parser.error("The output labels must be separate from the input video.")

    try:
        images = load_frames(args.video, set(args.frames), args.roi)
        rows = {}
        if args.output.exists():
            rows = index_frames(json.loads(args.output.read_text(encoding="utf-8-sig")), "Labels")
            if any(not isinstance(row["points"], list) or len(row["points"]) != 20 for row in rows.values()):
                raise ValueError("Existing labels must have 20 point slots per frame.")
        for index in images:
            rows.setdefault(index, {"frame_index": index, "points": [None] * 20})
        root = tk.Tk()
    except (OSError, ValueError, KeyError, TypeError, av.FFmpegError, tk.TclError) as error:
        parser.error(str(error))
    origin = args.roi[:2] if args.roi else (0, 0)
    label_video(root, images, rows, args.output, origin)


if __name__ == "__main__":
    main()
