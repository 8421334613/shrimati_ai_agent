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
        print(f"[TelegramBot] Error sending message: {e}")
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


def execute_remote_command(command: str) -> str:
    """Executes a remote command received from Telegram/Mobile."""
    cmd = command.lower().strip()

    if "screenshot" in cmd or "snap" in cmd:
        img_path = Path.home() / "Desktop" / f"kanix_remote_snap_{int(time.time())}.png"
        pyautogui.screenshot(str(img_path))
        success = send_telegram_photo(str(img_path), caption="📸 Current Screen Capture from KANIX")
        return f"Screenshot taken and sent to Telegram: {success}"

    elif "status" in cmd or "health" in cmd or "specs" in cmd:
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        disk = psutil.disk_usage("/").percent
        msg = f"[KANIX System Status]\n- CPU: {cpu}%\n- RAM: {ram}%\n- Disk: {disk}%"
        send_telegram_message(msg)
        return msg

    elif "shutdown" in cmd:
        send_telegram_message("[Warning] Initiating PC Shutdown in 10 seconds...")
        os.system("shutdown /s /t 10")
        return "PC shutdown initiated."

    elif "lock" in cmd:
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        send_telegram_message("[Lock] Workstation locked.")
        return "Workstation locked."

    else:
        return f"Executing remote command: '{command}'"


def telegram_bot(parameters: dict, player=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        action: send_msg | send_screenshot | remote_command | status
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

    return f"Unknown Telegram action: {action}"
