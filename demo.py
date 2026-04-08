import cv2
import numpy as np
import base64
import time
import paho.mqtt.client as mqtt
from ultralytics import YOLO

# =========================
# MQTT CONFIG
# =========================
BROKER = "192.168.1.7"   # ⚠️ CHANGE to your laptop IP
PORT = 1883

TOPIC_FRAME = "camera/frame"
TOPIC_WARNING = "vehicle/warning"

# =========================
# YOLO MODEL
# =========================
model = YOLO("yolov8n.pt")

# =========================
# SPEED CONFIG
# =========================
REAL_DISTANCE = 6  # meters
SPEED_LIMIT = 40   # km/h

vehicles = {}
frame_number = 0
fps = 10  # assumed (since ESP32 doesn't send FPS)

# =========================
# LINES (adjust later)
# =========================
LINE_Y1 = 200
LINE_Y2 = 500

# =========================
# MQTT CALLBACKS
# =========================
def on_connect(client, userdata, flags, rc):
    print("✅ Connected to MQTT Broker")
    client.subscribe(TOPIC_FRAME)

def on_message(client, userdata, msg):
    global frame_number

    try:
        # Decode image
        img_data = base64.b64decode(msg.payload)
        np_arr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

        if frame is None:
            return

        height, width = frame.shape[:2]

        # Draw lines
        cv2.line(frame, (0, LINE_Y1), (width, LINE_Y1), (0,255,0), 2)
        cv2.line(frame, (0, LINE_Y2), (width, LINE_Y2), (0,0,255), 2)

        # YOLO tracking
        results = model.track(frame, persist=True, verbose=False)

        for result in results:
            boxes = result.boxes

            if boxes.id is None:
                continue

            for box, track_id in zip(boxes, boxes.id):

                cls_id = int(box.cls[0])
                label = model.names[cls_id]

                if label not in ["car", "bus", "truck", "motorcycle"]:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cx = int((x1 + x2) / 2)
                cy = int((y1 + y2) / 2)

                track_id = int(track_id)

                if track_id not in vehicles:
                    vehicles[track_id] = {
                        "start_frame": None,
                        "speed": None,
                        "prev_y": cy
                    }

                prev_y = vehicles[track_id]["prev_y"]

                # CROSS LINE 1
                if prev_y < LINE_Y1 and cy >= LINE_Y1:
                    vehicles[track_id]["start_frame"] = frame_number

                # CROSS LINE 2
                if prev_y < LINE_Y2 and cy >= LINE_Y2:
                    if vehicles[track_id]["start_frame"] is not None:
                        frame_diff = frame_number - vehicles[track_id]["start_frame"]
                        time_taken = frame_diff / fps

                        if time_taken > 0:
                            speed = (REAL_DISTANCE / time_taken) * 3.6
                            speed = round(speed, 2)
                            vehicles[track_id]["speed"] = speed

                            print(f"🚗 Vehicle {track_id}: {speed} km/h")

                            # 🚨 WARNING CONDITION
                            if speed > SPEED_LIMIT:
                                print("⚠️ OVERSPEED DETECTED!")

                                client.publish(
                                    TOPIC_WARNING,
                                    f"Vehicle {track_id} overspeed: {speed} km/h"
                                )

                vehicles[track_id]["prev_y"] = cy

                # Draw box
                cv2.rectangle(frame, (x1,y1), (x2,y2), (255,0,0), 2)

                # Show speed
                if vehicles[track_id]["speed"] is not None:
                    cv2.putText(
                        frame,
                        f"{vehicles[track_id]['speed']} km/h",
                        (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0,255,255),
                        2
                    )

        # Show output
        cv2.imshow("Detection", frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            exit()

        frame_number += 1

    except Exception as e:
        print("Error:", e)

# =========================
# MQTT SETUP
# =========================
client = mqtt.Client()

client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, 60)

client.loop_forever()

def on_message(client, userdata, msg):
    recv_time = time.time() * 1000  # ms
    sent_time = float(msg.payload.decode())

    delay = recv_time - sent_time
    print(f"📡 Delay: {delay:.2f} ms")