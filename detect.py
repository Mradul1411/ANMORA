from ultralytics import YOLO
import cv2

video_path = "Data/raw_videos/video1.mp4"

cap = cv2.VideoCapture(video_path)
ok, frame = cap.read()
cap.release()

if not ok:
    print("Video nahi khuli. Path ya format check karo.")
    raise SystemExit

model = YOLO("yolov8n.pt")
results = model(frame, classes=[0, 2, 3, 5, 7])

annotated = results[0].plot()
cv2.imwrite("first_frame_detected.jpg", annotated)

print("Objects mile:", len(results[0].boxes))