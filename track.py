from ultralytics import YOLO
import cv2

video_path = "Data/raw_videos/video1.mp4"

cap = cv2.VideoCapture(video_path)
video_fps = cap.get(cv2.CAP_PROP_FPS)
cap.release()

stride = max(1, round(video_fps / 5))
print("Video FPS:", video_fps, "| stride:", stride)

model = YOLO("yolov8n.pt")

results = model.track(
    source=video_path,
    tracker="bytetrack.yaml",
    classes=[0, 2, 3, 5, 7],
    vid_stride=stride,
    save=True,
    stream=True,
    verbose=False
)

all_ids = set()
n = 0
for r in results:
    n += 1
    if r.boxes.id is not None:
        all_ids.update(r.boxes.id.int().tolist())
    if n % 25 == 0:
        print("processed", n, "frames")

print("Frames processed:", n)
print("Unique IDs:", len(all_ids))