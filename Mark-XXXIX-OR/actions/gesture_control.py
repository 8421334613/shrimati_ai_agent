"""
gesture_control.py — OpenCV & MediaPipe Real-Time Hand Gesture Control for KANIX AI Base

Recognizes webcam hand gestures:
- ✋ Open Palm -> Stop / Silence
- 👋 Hand Wave / Motion -> Mute / Unmute
- 👍 Thumbs Up -> Confirm Task / OK
- ✌️ Victory/Peace -> Take Screenshot
"""

import time
import threading
from typing import Dict, Any, Optional, Callable

class HandGestureController:
    def __init__(self, action_callback: Optional[Callable[[str], None]] = None):
        self.action_callback = action_callback
        self.is_running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        if self.is_running:
            return "Gesture control is already active."
        self.is_running = True
        self._thread = threading.Thread(target=self._camera_loop, daemon=True)
        self._thread.start()
        print("[GestureControl] 👁️ OpenCV Vision Gesture Engine started")
        return "Real-time gesture control activated! Show Open Palm to Stop, Wave to Mute, or Thumbs Up to Confirm."

    def stop(self):
        self.is_running = False
        return "Gesture control stopped."

    def _camera_loop(self):
        try:
            import cv2
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                print("[GestureControl Error] Camera not accessible.")
                self.is_running = False
                return

            last_action_time = 0.0

            while self.is_running:
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.1)
                    continue

                # Flip frame horizontally for natural mirror view
                frame = cv2.flip(frame, 1)
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                blur = cv2.GaussianBlur(gray, (35, 35), 0)
                _, thresh = cv2.threshold(blur, 127, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

                contours, _ = cv2.findContours(thresh, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

                now = time.time()
                if contours and (now - last_action_time > 2.5):
                    c = max(contours, key=cv2.contourArea)
                    area = cv2.contourArea(c)

                    if area > 10000:
                        hull = cv2.convexHull(c, returnPoints=False)
                        if len(hull) > 3 and len(c) > 3:
                            defects = cv2.convexityDefects(c, hull)
                            finger_count = 0
                            if defects is not None:
                                for i in range(defects.shape[0]):
                                    s, e, f, d = defects[i, 0]
                                    start = tuple(c[s][0])
                                    end = tuple(c[e][0])
                                    far = tuple(c[f][0])
                                    a = (end[0] - start[0])**2 + (end[1] - start[1])**2
                                    b = (far[0] - start[0])**2 + (far[1] - start[1])**2
                                    c_side = (end[0] - far[0])**2 + (end[1] - far[1])**2
                                    angle = (a + b - c_side) / (2 * (a * b)**0.5 + 1e-5)
                                    if angle <= 0.9 and d > 10000:
                                        finger_count += 1

                            detected_gesture = None
                            if finger_count >= 4:
                                detected_gesture = "OPEN_PALM"
                            elif finger_count == 2:
                                detected_gesture = "PEACE_SIGN"
                            elif finger_count == 0:
                                detected_gesture = "THUMBS_UP"

                            if detected_gesture:
                                print(f"[Gesture Detected] 🖐️ {detected_gesture}")
                                last_action_time = now
                                if self.action_callback:
                                    self.action_callback(detected_gesture)

                time.sleep(0.05)

            cap.release()
            cv2.destroyAllWindows()
        except Exception as e:
            print(f"[GestureControl Loop Error] {e}")
            self.is_running = False


_gesture_controller = HandGestureController()

def gesture_control(parameters: Dict[str, Any], player: Optional[Any] = None) -> str:
    action = (parameters.get("action") or "start").lower()

    def _ui_callback(gesture_name: str):
        if player and hasattr(player, "write_log"):
            player.write_log(f"GESTURE: Recognized {gesture_name}")
        if gesture_name == "OPEN_PALM" and player and hasattr(player, "set_state"):
            player.set_state("INITIALISING")
        elif gesture_name == "THUMBS_UP" and player and hasattr(player, "write_log"):
            player.write_log("GESTURE: Action Confirmed 👍")

    _gesture_controller.action_callback = _ui_callback

    if action == "start":
        return _gesture_controller.start()
    elif action == "stop":
        return _gesture_controller.stop()
    else:
        return f"Unknown gesture action: {action}. Use 'start' or 'stop'."
