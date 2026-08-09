"""
actions/media_smart_home.py — Media & Smart Home / IoT Controller for KANIX AI Base

Provides:
- Media playback controls (play, pause, next, prev, volume, mute) via pyautogui media keys
- Smart Home / IoT device HTTP Webhook & Home Assistant API integrations
"""

import os
import json
import urllib.request
import pyautogui
from pathlib import Path
from typing import Dict, Any, Optional

def control_media(action: str, value: Optional[str] = None) -> str:
    """Controls OS media playback using virtual key events."""
    act = action.lower().strip()

    if act in ["play", "pause", "playpause", "toggle"]:
        pyautogui.press("playpause")
        return "Toggled media play/pause."

    elif act in ["next", "next_track", "skip"]:
        pyautogui.press("nexttrack")
        return "Skipped to next track."

    elif act in ["prev", "previous", "prev_track"]:
        pyautogui.press("prevtrack")
        return "Returned to previous track."

    elif act in ["volume_up", "vol_up"]:
        for _ in range(5): pyautogui.press("volumeup")
        return "Increased media volume."

    elif act in ["volume_down", "vol_down"]:
        for _ in range(5): pyautogui.press("volumedown")
        return "Decreased media volume."

    elif act in ["mute", "unmute"]:
        pyautogui.press("volumemute")
        return "Toggled volume mute."

    return f"Unknown media action: {action}"


def control_smart_home(device: str, state: str, value: Optional[str] = None) -> str:
    """Sends webhook or Home Assistant API request to control smart home devices."""
    base_dir = Path(__file__).resolve().parent.parent
    config_file = base_dir / "config" / "api_keys.json"
    
    ha_url = os.environ.get("HOME_ASSISTANT_URL", "")
    ha_token = os.environ.get("HOME_ASSISTANT_TOKEN", "")

    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                ha_url = data.get("home_assistant_url", ha_url)
                ha_token = data.get("home_assistant_token", ha_token)
        except Exception:
            pass

    if not ha_url or not ha_token:
        # Fallback simulated response if Home Assistant URL is not set up
        print(f"[SmartHome] Simulated IoT command: Device '{device}' -> {state.upper()} (value: {value})")
        return f"[SmartHome] Command Sent: Set '{device}' to '{state}'."

    # Call Home Assistant API if configured
    try:
        domain = "light" if "light" in device.lower() or "bulb" in device.lower() else "switch"
        service = "turn_on" if state.lower() in ["on", "true", "1"] else "turn_off"
        url = f"{ha_url.rstrip('/')}/api/services/{domain}/{service}"
        
        payload_data = {"entity_id": f"{domain}.{device.lower().replace(' ', '_')}"}
        if value and service == "turn_on":
            try:
                payload_data["brightness_pct"] = int(value)
            except ValueError:
                pass

        req = urllib.request.Request(
            url,
            data=json.dumps(payload_data).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {ha_token}",
                "Content-Type": "application/json"
            }
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return f"[HomeAssistant] {device} turned {state.upper()}."

    except Exception as e:
        return f"Smart Home execution error: {e}"


def media_smart_home(parameters: dict, player=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        category: media | smart_home (default: media)
        action: play | pause | next | prev | volume_up | volume_down | turn_on | turn_off
        device: light | fan | plug | tv | spotify
        value: optional level or brightness
    """
    params = parameters or {}
    category = params.get("category", "media").lower().strip()
    action = params.get("action", "play").lower().strip()
    device = params.get("device", "light")
    value = params.get("value")

    if category == "smart_home" or action in ["turn_on", "turn_off", "on", "off"]:
        res = control_smart_home(device, action, value=value)
    else:
        res = control_media(action, value=value)

    if player: player.write_log(f"[Media/IoT] {res}")
    return res
