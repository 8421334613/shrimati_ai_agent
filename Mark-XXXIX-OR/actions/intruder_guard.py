import ctypes
import json
import os
import sys
import time
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from or_client import client
from actions.telegram_bot import send_telegram_photo, send_telegram_message

_GUARD_ACTIVE = False
_GUARD_THREAD = None

def capture_webcam_frame(output_path: str = None) -> str:
    """Captures a stealth frame from default webcam."""
    if not output_path:
        output_path = str(Path.home() / "Desktop" / f"kanix_intruder_{int(time.time())}.jpg")

    try:
        import cv2
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)

        if cap.isOpened():
            # Warmup camera
            for _ in range(5):
                cap.read()
            ret, frame = cap.read()
            cap.release()
            if ret and frame is not None:
                cv2.imwrite(output_path, frame)
                return output_path
    except Exception as cv_err:
        print(f"[IntruderGuard] OpenCV capture note: {cv_err}")

    return ""


def check_frame_for_intruder(photo_path: str) -> dict:
    """Analyzes webcam frame using Vision AI to detect human presence/intruders."""
    if not photo_path or not os.path.exists(photo_path):
        return {"intruder_detected": False, "description": "No photo captured"}

    prompt = (
        "Analyze this webcam security image carefully. "
        "Is there a human face or person visible in front of the camera?\n"
        "Return ONLY a JSON object with keys:\n"
        "- intruder_detected (boolean, true if any human face/person is seen)\n"
        "- description (string, 1 short sentence summarizing what you see)"
    )

    try:
        res = client.vision_from_file(
            prompt=prompt,
            image_path=photo_path,
            system="Return ONLY valid JSON. No markdown, no commentary.",
            max_tokens=256
        )
        clean = res.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1].replace("json", "").strip()

        data = json.loads(clean)
        return {
            "intruder_detected": bool(data.get("intruder_detected", False)),
            "description": str(data.get("description", "Person detected"))
        }
    except Exception as e:
        print(f"[IntruderGuard] Vision AI analysis note: {e}")

    return {"intruder_detected": False, "description": "Analysis error"}


def trigger_intruder_alert(photo_path: str, description: str = ""):
    """Sends Telegram photo alert to mobile phone and locks Windows workstation."""
    caption = (
        f"🚨 *SECURITY INTRUDER ALERT!*\n"
        f"An unauthorized person was detected in front of your PC!\n"
        f"📝 *AI Details*: {description or 'Human face detected'}\n"
        f"🔒 *Action*: Workstation screen locked automatically."
    )
    send_telegram_photo(photo_path, caption=caption)
    
    # Lock workstation screen
    try:
        ctypes.windll.user32.LockWorkStation()
        print("[IntruderGuard] 🔒 Workstation locked due to intruder detection!")
    except Exception as lock_err:
        print(f"[IntruderGuard] Lock workstation error: {lock_err}")


def _guard_worker(interval_seconds: int = 15):
    global _GUARD_ACTIVE
    print(f"[IntruderGuard] 🛡️ AI Intruder Guardian ARMED. Checking webcam every {interval_seconds}s...")
    send_telegram_message("🛡️ *AI Intruder Security Guardian ARMED*.\nWebcam monitoring active.")

    while _GUARD_ACTIVE:
        try:
            photo = capture_webcam_frame()
            if photo:
                result = check_frame_for_intruder(photo)
                if result.get("intruder_detected"):
                    print(f"[IntruderGuard] 🚨 INTRUDER DETECTED: {result.get('description')}")
                    trigger_intruder_alert(photo, result.get("description"))
                    time.sleep(30) # Delay after trigger
                else:
                    # Cleanup clean photo
                    try:
                        os.remove(photo)
                    except Exception:
                        pass
        except Exception as e:
            print(f"[IntruderGuard] Guard loop note: {e}")

        time.sleep(interval_seconds)


def start_intruder_guard(interval_seconds: int = 15) -> str:
    global _GUARD_ACTIVE, _GUARD_THREAD
    if _GUARD_ACTIVE:
        return "AI Intruder Guardian is already armed and monitoring."

    _GUARD_ACTIVE = True
    _GUARD_THREAD = threading.Thread(target=_guard_worker, args=(interval_seconds,), daemon=True)
    _GUARD_THREAD.start()
    return f"AI Intruder Security Guardian ARMED (Polling interval: {interval_seconds}s)."


def stop_intruder_guard() -> str:
    global _GUARD_ACTIVE
    _GUARD_ACTIVE = False
    send_telegram_message("🛡️ *AI Intruder Security Guardian DISARMED*.")
    return "AI Intruder Security Guardian DISARMED."


def intruder_guard_action(data: dict) -> str:
    action = data.get("action", "status").lower().strip()
    if action in ["arm", "start", "enable"]:
        return start_intruder_guard()
    elif action in ["disarm", "stop", "disable"]:
        return stop_intruder_guard()
    elif action == "capture":
        photo = capture_webcam_frame()
        if photo:
            res = check_frame_for_intruder(photo)
            if res.get("intruder_detected"):
                trigger_intruder_alert(photo, res.get("description"))
                return f"Intruder detected & alert sent: {res.get('description')}"
            return f"No intruder detected in webcam frame ({res.get('description')})."
        return "Could not capture webcam frame."

    return f"Intruder Guardian status: {'ARMED' if _GUARD_ACTIVE else 'DISARMED'}"


if __name__ == "__main__":
    print("--- IntruderGuard Self-Test ---")
    print(intruder_guard_action({"action": "status"}))
