from ultralytics import YOLO
import cv2

cap = cv2.VideoCapture("long_video.mp4")
cap.set(cv2.CAP_PROP_POS_MSEC, 5 * 60 * 1000)
ok, frame = cap.read()
cap.release()

if not ok:
    print("frame nahi mila")
    raise SystemExit

model = YOLO("yolov8n.pt")
results = model(frame, classes=[0, 2, 3, 5, 7])
cv2.imwrite("long_test.jpg", results[0].plot())
print("Objects mile:", len(results[0].boxes))



