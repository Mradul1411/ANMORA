from ultralytics import YOLO
import pandas as pd
import cv2
import time
from collections import Counter

video_path = "long_video.mp4"
bin_seconds = 10
target_fps = 5

cap = cv2.VideoCapture(video_path)
video_fps = cap.get(cv2.CAP_PROP_FPS)
cap.release()

stride = max(1, round(video_fps / target_fps))
processed_fps = video_fps / stride
print("Video FPS:", video_fps, "| stride:", stride)

model = YOLO("yolov8n.pt")

results = model.track(
    source=video_path,
    tracker="bytetrack.yaml",
    classes=[2, 3, 5, 7],
    vid_stride=stride,
    stream=True,
    verbose=False
)

bins = {}
id_frames = Counter()
frame_counter = 0
start = time.time()

for r in results:
    timestamp = frame_counter / processed_fps
    b = int(timestamp // bin_seconds)

    if b not in bins:
        bins[b] = {"frame_counts": [], "ids": set()}

    bins[b]["frame_counts"].append(len(r.boxes))

    if r.boxes.id is not None:
        ids_now = r.boxes.id.int().tolist()
        bins[b]["ids"].update(ids_now)
        id_frames.update(ids_now)

    frame_counter += 1
    if frame_counter % 250 == 0:
        mins_done = timestamp / 60
        print("processed", frame_counter, "frames | video time:", round(mins_done, 1), "min | elapsed:", round((time.time() - start) / 60, 1), "min")

stable_ids = {i for i, c in id_frames.items() if c >= 3}

rows = []
for b, d in sorted(bins.items()):
    rows.append({
        "time_sec": b * bin_seconds,
        "density": sum(d["frame_counts"]) / len(d["frame_counts"]),
        "flow": len(d["ids"] & stable_ids)
    })

df = pd.DataFrame(rows)
df.to_csv("counts_long.csv", index=False)

print(df.head(10))
print("Rows:", len(df))
print("Stable IDs:", len(stable_ids), "of", len(id_frames))