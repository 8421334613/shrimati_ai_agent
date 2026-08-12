"""
tts_engine.py — Advanced Speech Synthesis Engine for KANIX AI Base

Provides high-definition Microsoft Edge Neural voices (edge-tts) for English & Hindi,
with offline pyttsx3 fallback.
"""

import os
import sys
import asyncio
import tempfile
import threading
from pathlib import Path
from typing import Optional

class TTSEngine:
    def __init__(self, voice: str = "hi-IN-SwaraNeural", rate: str = "+0%", pitch: str = "+0Hz"):
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self._lock = threading.Lock()

    async def _async_speak(self, text: str, output_file: str) -> bool:
        try:
            import edge_tts
            communicate = edge_tts.Communicate(text, self.voice, rate=self.rate, pitch=self.pitch)
            await communicate.save(output_file)
            return True
        except Exception as e:
            print(f"[TTS] ⚠️ edge-tts error: {e}")
            return False

    def speak(self, text: str, voice: Optional[str] = None) -> bool:
        """Synthesizes and plays audio asynchronously."""
        if not text or not text.strip():
            return False

        target_voice = voice or self.voice
        temp_dir = Path(tempfile.gettempdir())
        out_wav = temp_dir / "kanix_tts_output.mp3"

        def _runner():
            with self._lock:
                try:
                    # Attempt edge-tts synthesis
                    import edge_tts
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    communicate = edge_tts.Communicate(text, target_voice, rate=self.rate, pitch=self.pitch)
                    loop.run_until_complete(communicate.save(str(out_wav)))
                    loop.close()

                    # Play audio using native Windows winmm API or system player
                    if sys.platform == "win32":
                        import ctypes
                        winmm = ctypes.windll.winmm
                        winmm.mciSendStringW(f'open "{out_wav}" type mpegvideo alias kanix_sound', None, 0, 0)
                        winmm.mciSendStringW('play kanix_sound wait', None, 0, 0)
                        winmm.mciSendStringW('close kanix_sound', None, 0, 0)
                    elif sys.platform == "darwin":
                        os.system(f'afplay "{out_wav}"')
                    else:
                        os.system(f'aplay "{out_wav}"')

                    return True
                except Exception as e:
                    print(f"[TTS] ⚠️ Edge-TTS playback fallback to PyTTSx3: {e}")
                    self._speak_pyttsx3(text)

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        return True

    def _speak_pyttsx3(self, text: str):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 175)
            engine.say(text)
            engine.runAndWait()
        except Exception as e:
            print(f"[TTS Fallback Error] {e}")


_tts_instance = TTSEngine()

def speak_text(text: str, voice: Optional[str] = None):
    return _tts_instance.speak(text, voice)
