import json
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageTk

root = Path(__file__).resolve().parents[1]
annotations = root / "data" / "annotations"
reference = annotations / "anterior_reference.json"
combined = annotations / "anterior_reference_plus_pilot01.json"
crop = root / "results" / "pilot01" / "pilot01_clean.png"

rows = json.loads(reference.read_text(encoding="utf-8"))
with Image.open(crop) as source:
    original = source.convert("RGB")

window = tk.Tk()
window.title("MedVision — label pilot01")
preview = original.copy()
preview.thumbnail((
    int(window.winfo_screenwidth() * 0.75),
    int(window.winfo_screenheight() * 0.75),
))
photo = ImageTk.PhotoImage(preview)
status = tk.Label(window)
status.pack()
canvas = tk.Canvas(window, width=preview.width, height=preview.height,
                   highlightthickness=0)
canvas.pack()
canvas.create_image(0, 0, anchor="nw", image=photo)

points = []
accepted = False

def refresh():
    canvas.delete("mark")
    for number, point in enumerate(points, 1):
        if point is None:
            continue
        x = point[0] * (preview.width - 1) / (original.width - 1)
        y = point[1] * (preview.height - 1) / (original.height - 1)
        canvas.create_oval(x-3, y-3, x+3, y+3, fill="lime", tags="mark")
        canvas.create_text(x+7, y, text=str(number), fill="white",
                           anchor="w", tags="mark")
    if len(points) < 12:
        status.config(text=f"Landmark {len(points)+1} of 12 — click its location or press S to skip")
    else:
        status.config(text="Review your points. Enter = save and train. Backspace = undo.")

def click(event):
    if len(points) < 12:
        x = round(event.x * (original.width - 1) / (preview.width - 1))
        y = round(event.y * (original.height - 1) / (preview.height - 1))
        points.append([x, y])
        refresh()

def skip(event):
    if len(points) < 12:
        points.append(None)
        refresh()

def undo(event):
    if points:
        points.pop()
        refresh()

def finish(event):
    global accepted
    if len(points) == 12 and any(p is not None for p in points):
        accepted = True
        window.destroy()

canvas.bind("<Button-1>", click)
window.bind("s", skip)
window.bind("<BackSpace>", undo)
window.bind("<Return>", finish)
refresh()
window.mainloop()

if not accepted:
    sys.exit("Labeling closed before confirmation. Training did not start.")

rows.append({
    "image": Path(os.path.relpath(crop, annotations)).as_posix(),
    "points": points + [None] * 8,
})
combined.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(f"Saved training annotations to {combined}", flush=True)

subprocess.run([
    sys.executable, str(root / "tools" / "train_landmarks.py"),
    str(combined), "--steps", "2000",
    "--output", str(root / "results" / "reference_plus_pilot01"),
], cwd=root, check=True)