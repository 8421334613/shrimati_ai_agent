"""
actions/telegram_bot.py — Remote Control Bot & Telegram Integration for KANIX AI Base

Allows remote control of PC via Telegram bot:
- Take screenshot & send to phone
- System status / CPU / RAM check
- Shutdown / Restart PC remotely
- Execute AI prompts remotely
- Send Telegram alerts / notifications
"""

import os
import json
import time
import urllib.request
import urllib.parse
import pyautogui
import psutil
from pathlib import Path
from typing import Dict, Any, Optional

def _get_telegram_config() -> tuple:
    """Loads telegram bot token and default chat_id from api_keys.json or env."""
    base_dir = Path(__file__).resolve().parent.parent
    config_file = base_dir / "config" / "api_keys.json"
    
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")

    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                bot_token = data.get("telegram_bot_token", bot_token)
                chat_id = data.get("telegram_chat_id", chat_id)
        except Exception:
            pass

    return bot_token, chat_id


def send_telegram_message(text: str, chat_id: Optional[str] = None) -> bool:
    """Sends a text message to Telegram user/chat via Telegram Bot API."""
    token, default_chat_id = _get_telegram_config()
    target_chat = chat_id or default_chat_id

    if not token or not target_chat:
        print("[TelegramBot] [Warning] Bot token or chat_id not configured in config/api_keys.json")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": target_chat, "text": text, "parse_mode": "Markdown"}).encode("utf-8")

    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except Exception as e:
        # Fallback without parse_mode
        try:
            payload_plain = json.dumps({"chat_id": target_chat, "text": text}).encode("utf-8")
            req_plain = urllib.request.Request(url, data=payload_plain, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req_plain, timeout=10) as resp2:
                return resp2.status == 200
        except Exception as e2:
            print(f"[TelegramBot] Error sending message: {e2}")
            return False


def send_telegram_photo(photo_path: str, caption: str = "", chat_id: Optional[str] = None) -> bool:
    """Sends a photo/screenshot to Telegram chat."""
    token, default_chat_id = _get_telegram_config()
    target_chat = chat_id or default_chat_id

    if not token or not target_chat or not os.path.exists(photo_path):
        return False

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
    
    with open(photo_path, "rb") as f:
        photo_bytes = f.read()

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="chat_id"\r\n\r\n{target_chat}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="photo"; filename="screenshot.png"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + photo_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"[TelegramBot] Error sending photo: {e}")
        return False


def execute_remote_command(command: str, chat_id: Optional[str] = None) -> str:
    """Executes a remote command received from Telegram/Mobile."""
    cmd = command.lower().strip()

    if "screenshot" in cmd or "snap" in cmd or "screen" in cmd:
        img_path = Path.home() / "Desktop" / f"kanix_remote_snap_{int(time.time())}.png"
        pyautogui.screenshot(str(img_path))
        success = send_telegram_photo(str(img_path), caption="📸 Current Desktop Screen Capture from KANIX", chat_id=chat_id)
        return f"Screenshot taken and sent to Telegram: {success}"

    elif "status" in cmd or "health" in cmd or "specs" in cmd:
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        disk = psutil.disk_usage("/").percent
        msg = f"📊 *[KANIX System Status]*\n- ⚡ CPU Usage: {cpu}%\n- 🧠 RAM Usage: {ram}%\n- 💾 Disk Usage: {disk}%"
        send_telegram_message(msg, chat_id=chat_id)
        return msg

    elif "shutdown" in cmd:
        send_telegram_message("⚠️ [Warning] Initiating PC Shutdown in 10 seconds...", chat_id=chat_id)
        os.system("shutdown /s /t 10")
        return "PC shutdown initiated."

    elif "restart" in cmd:
        send_telegram_message("🔄 [Warning] Initiating PC Restart in 10 seconds...", chat_id=chat_id)
        os.system("shutdown /r /t 10")
        return "PC restart initiated."

    elif "cancel" in cmd or "abort" in cmd:
        os.system("shutdown /a")
        send_telegram_message("✅ Cancelled scheduled shutdown/restart.", chat_id=chat_id)
        return "Shutdown cancelled."

    elif "arm" in cmd:
        from actions.intruder_guard import start_intruder_guard
        return start_intruder_guard()

    elif "disarm" in cmd:
        from actions.intruder_guard import stop_intruder_guard
        return stop_intruder_guard()

    elif "track" in cmd or "price" in cmd:
        from actions.price_tracker import price_tracker_action
        parts = cmd.split()
        target = 1000.0
        for p in parts:
            if p.replace(".", "").isdigit():
                target = float(p)
                break
        return price_tracker_action({"action": "add", "item": command, "price": target, "chat_id": chat_id})

    elif "lock" in cmd:
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        send_telegram_message("🔒 [Lock] Workstation locked.", chat_id=chat_id)
        return "Workstation locked."

    else:
        return f"Executing remote command: '{command}'"


def start_telegram_polling():
    """Background listener loop for incoming Telegram commands & voice notes from mobile phone."""
    import threading
    token, _ = _get_telegram_config()
    if not token:
        print("[TelegramBot] Polling skipped: telegram_bot_token missing in config/api_keys.json")
        return

    def _poll_worker():
        last_update_id = 0
        print("[TelegramBot] Remote Control Bot active & listening for phone commands...")
        while True:
            try:
                url = f"https://api.telegram.org/bot{token}/getUpdates?offset={last_update_id + 1}&timeout=30"
                req = urllib.request.Request(url, headers={"User-Agent": "KANIX Remote Agent"})
                with urllib.request.urlopen(req, timeout=35) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8"))
                        for result in data.get("result", []):
                            last_update_id = result.get("update_id", last_update_id)
                            msg = result.get("message", {})
                            chat_id = str(msg.get("chat", {}).get("id", ""))
                            text = msg.get("text", "").strip()
                            voice = msg.get("voice") or msg.get("audio")

                            if chat_id:
                                # Auto-save chat_id to api_keys.json if not present
                                try:
                                    config_file = Path(__file__).resolve().parent.parent / "config" / "api_keys.json"
                                    if config_file.exists():
                                        with open(config_file, "r+", encoding="utf-8") as f:
                                            cfg = json.load(f)
                                            if not cfg.get("telegram_chat_id"):
                                                cfg["telegram_chat_id"] = chat_id
                                                f.seek(0)
                                                json.dump(cfg, f, indent=4)
                                                f.truncate()
                                except Exception:
                                    pass

                                # Handle voice note audio
                                if voice:
                                    file_id = voice.get("file_id")
                                    print(f"[TelegramBot] Received voice note audio ({chat_id}): file_id={file_id}")
                                    try:
                                        from actions.voice_memo_agent import process_telegram_voice_memo
                                        process_telegram_voice_memo(file_id, chat_id)
                                    except Exception as v_err:
                                        print(f"[TelegramBot] Voice note error: {v_err}")

                                elif text:
                                    print(f"[TelegramBot] Received phone command ({chat_id}): '{text}'")
                                    response_text = execute_remote_command(text, chat_id=chat_id)
                                    send_telegram_message(f"🤖 *KANIX Remote Output*:\n{response_text}", chat_id=chat_id)
            except Exception as e:
                time.sleep(5)

    t = threading.Thread(target=_poll_worker, daemon=True)
    t.start()


def telegram_bot(parameters: dict, player=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        action: send_msg | send_screenshot | remote_command | status | start_listener
        text: message text or command
        chat_id: optional target telegram chat id
    """
    params = parameters or {}
    action = params.get("action", "send_msg").lower().strip()
    text = params.get("text", "")
    chat_id = params.get("chat_id")

    if action == "send_msg":
        if not text:
            return "No text provided for Telegram message."
        ok = send_telegram_message(text, chat_id=chat_id)
        res = "Telegram message sent successfully." if ok else "Failed to send Telegram message (check API key)."
        if player: player.write_log(f"[Telegram] {res}")
        return res

    elif action == "send_screenshot":
        img_path = Path.home() / "Desktop" / "kanix_telegram_snap.png"
        pyautogui.screenshot(str(img_path))
        ok = send_telegram_photo(str(img_path), caption=text or "📸 KANIX Desktop Screen", chat_id=chat_id)
        res = "Screenshot sent to Telegram." if ok else "Failed to send screenshot."
        if player: player.write_log(f"[Telegram] {res}")
        return res

    elif action == "remote_command":
        if not text:
            return "No remote command specified."
        return execute_remote_command(text)

    elif action == "status":
        return execute_remote_command("status")

    elif action == "start_listener":
        start_telegram_polling()
        return "Telegram phone remote control listener started."

    return f"Unknown Telegram action: {action}"
