"""
hotkeys.py — Global Hotkeys & System Tray Shortcut Manager for KANIX AI Base

Listens for system-wide shortcut keys:
- Ctrl + Alt + K : Show / Hide / Summon KANIX Assistant overlay
- Ctrl + Alt + M : Quick Mute / Unmute
"""

import threading
from typing import Callable, Optional

class GlobalHotkeyManager:
    def __init__(self, toggle_ui_callback: Optional[Callable[[], None]] = None, toggle_mute_callback: Optional[Callable[[], None]] = None):
        self.toggle_ui_callback = toggle_ui_callback
        self.toggle_mute_callback = toggle_mute_callback
        self._running = False

    def start(self):
        if self._running:
            return
        self._running = True

        def _hotkey_loop():
            try:
                import keyboard
                if self.toggle_ui_callback:
                    keyboard.add_hotkey("ctrl+alt+k", self.toggle_ui_callback)
                if self.toggle_mute_callback:
                    keyboard.add_hotkey("ctrl+alt+m", self.toggle_mute_callback)
                print("[Hotkeys] ⌨️ Registered global shortcuts: Ctrl+Alt+K (Toggle UI), Ctrl+Alt+M (Toggle Mute)")
                keyboard.wait()
            except Exception as e:
                print(f"[Hotkeys Warning] Keyboard hook: {e}")

        t = threading.Thread(target=_hotkey_loop, daemon=True)
        t.start()


_hotkey_instance: Optional[GlobalHotkeyManager] = None

def register_global_hotkeys(toggle_ui: Callable[[], None], toggle_mute: Optional[Callable[[], None]] = None):
    global _hotkey_instance
    _hotkey_instance = GlobalHotkeyManager(toggle_ui_callback=toggle_ui, toggle_mute_callback=toggle_mute)
    _hotkey_instance.start()
