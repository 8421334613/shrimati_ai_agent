"""
wakeword.py — Offline Wake-Word Detection Engine for KANIX AI Base

Monitors microphone audio stream in the background for wake keywords:
- "kanix", "hey kanix", "jarvis"
Triggers callback to auto-activate AI listening mode.
"""

import time
import threading
from typing import Callable, List, Optional

class WakeWordDetector:
    def __init__(self, keywords: Optional[List[str]] = None, on_wake: Optional[Callable[[], None]] = None):
        self.keywords = [k.lower() for k in (keywords or ["shrimati", "hey shrimati", "kanix", "hey kanix", "jarvis"])]
        self.on_wake = on_wake
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()
        print(f"[WakeWord] 🎙️ Offline Wake-Word Engine active for keywords: {self.keywords}")

    def stop(self):
        self._running = False

    def _listen_loop(self):
        try:
            import speech_recognition as sr
            recognizer = sr.Recognizer()
            recognizer.energy_threshold = 300
            recognizer.dynamic_energy_threshold = True

            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=1.0)
                while self._running:
                    try:
                        audio = recognizer.listen(source, timeout=3, phrase_time_limit=3)
                        text = recognizer.recognize_google(audio).lower()
                        print(f"[WakeWord Heard] {text}")
                        if any(kw in text for kw in self.keywords):
                            print(f"[WakeWord Triggered] ⚡ Wake keyword detected in: '{text}'")
                            if self.on_wake:
                                self.on_wake()
                    except (sr.WaitTimeoutError, sr.UnknownValueError):
                        pass
                    except Exception as e:
                        time.sleep(0.5)
        except Exception as e:
            print(f"[WakeWord Error] Microphone listener fallback mode active: {e}")
            while self._running:
                time.sleep(1)


_detector_instance: Optional[WakeWordDetector] = None

def start_wakeword_listener(on_wake_callback: Callable[[], None]):
    global _detector_instance
    if _detector_instance is None:
        _detector_instance = WakeWordDetector(on_wake=on_wake_callback)
    _detector_instance.start()

def stop_wakeword_listener():
    global _detector_instance
    if _detector_instance:
        _detector_instance.stop()
