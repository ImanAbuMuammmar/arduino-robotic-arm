import cv2
import mediapipe as mp
import serial
import time
import math
import urllib.request
from pathlib import Path

PORT = "COM2"
BAUD = 9600
MODEL = Path(__file__).with_name("hand_landmarker.task")
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)

CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)
]


def limit_map(value, low, high, out_low=20, out_high=160):
    value = max(low, min(high, value))
    return int(out_low + (value - low) * (out_high - out_low) / (high - low))


def main():
    if not MODEL.exists():
        print("Downloading hand model...")
        urllib.request.urlretrieve(MODEL_URL, MODEL)

    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=1
    )

    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not camera.isOpened():
        raise RuntimeError("Camera was not found.")

    connection = serial.Serial(PORT, BAUD, timeout=0.05)
    time.sleep(0.5)
    connection.write(b"H\n")

    last_send = 0
    last_timestamp = 0

    try:
        with mp.tasks.vision.HandLandmarker.create_from_options(options) as detector:
            while True:
                ok, frame = camera.read()
                if not ok:
                    break

                frame = cv2.flip(frame, 1)
                height, width = frame.shape[:2]
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

                timestamp = max(int(time.monotonic() * 1000), last_timestamp + 1)
                last_timestamp = timestamp
                result = detector.detect_for_video(image, timestamp)

                message = "Show your hand to control the arm"

                if result.hand_landmarks:
                    hand = result.hand_landmarks[0]

                    # Hand position controls the base and shoulder.
                    base = limit_map(hand[9].x, 0.05, 0.95)
                    shoulder = limit_map(1 - hand[9].y, 0.05, 0.95)

                    # Thumb-index distance controls the gripper.
                    pinch = math.hypot(
                        hand[4].x - hand[8].x,
                        hand[4].y - hand[8].y
                    )
                    palm_width = math.hypot(
                        hand[5].x - hand[17].x,
                        hand[5].y - hand[17].y
                    )
                    ratio = pinch / max(palm_width, 0.001)
                    gripper = limit_map(ratio, 0.15, 1.0)

                    angles = [base, shoulder, 90, gripper]
                    message = (
                        f"BASE {base}  SHOULDER {shoulder}  "
                        f"ELBOW 90  GRIPPER {gripper}"
                    )

                    for start, end in CONNECTIONS:
                        p1 = (int(hand[start].x * width), int(hand[start].y * height))
                        p2 = (int(hand[end].x * width), int(hand[end].y * height))
                        cv2.line(frame, p1, p2, (0, 255, 0), 2)

                    for point in hand:
                        x = int(point.x * width)
                        y = int(point.y * height)
                        cv2.circle(frame, (x, y), 4, (0, 100, 255), -1)

                    if time.monotonic() - last_send >= 0.12:
                        command = "G," + ",".join(map(str, angles)) + "\n"
                        connection.write(command.encode())
                        last_send = time.monotonic()

                cv2.putText(
                    frame, message, (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2
                )
                cv2.putText(
                    frame, "Press Q to quit", (10, height - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2
                )
                cv2.imshow("Camera Hand Control", frame)

                # Clear incoming angle reports so the serial buffer stays current.
                while connection.in_waiting:
                    connection.readline()

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    finally:
        connection.write(b"H\n")
        connection.close()
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()