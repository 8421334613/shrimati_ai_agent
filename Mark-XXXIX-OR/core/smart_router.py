"""
smart_router.py — Dynamic Model Router & Offline Failover for KANIX AI Base

Monitors network connectivity and routes user prompts through the optimal available provider:
1. Gemini API (Primary Cloud)
2. OpenRouter API (Secondary Cloud)
3. Local Ollama (Offline Fallback)
"""

import json
import urllib.request
import urllib.error
import socket
import sys
import io
from pathlib import Path
from typing import Dict, Any, Optional

if hasattr(sys.stdout, "reconfigure"):
    try: sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass
if hasattr(sys.stderr, "reconfigure"):
    try: sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

from core.ollama_fallback import is_ollama_available, query_ollama

def check_internet(host: str = "8.8.8.8", port: int = 53, timeout: float = 1.5) -> bool:
    """Fast check to determine internet connectivity."""
    try:
        socket.setdefaulttimeout(timeout)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
        return True
    except Exception:
        return False


def load_api_keys() -> Dict[str, str]:
    """Loads configured API keys from config/api_keys.json."""
    try:
        base_dir = Path(__file__).resolve().parent.parent
        config_path = base_dir / "config" / "api_keys.json"
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


class SmartLLMRouter:
    def __init__(self):
        self.keys = load_api_keys()

    def query(self, prompt: str, system_prompt: Optional[str] = None) -> Dict[str, Any]:
        """
        Routes the prompt to the best available provider.
        Returns dict with status, provider, model, and response text.
        """
        has_net = check_internet()
        gemini_key = self.keys.get("gemini_api_key", "")
        openrouter_key = self.keys.get("openrouter_api_key", "")

        # 1. Primary: Gemini API
        if has_net and gemini_key and gemini_key.startswith("AIzaSy"):
            try:
                from google import genai
                client = genai.Client(api_key=gemini_key)
                contents = f"{system_prompt}\n\nUser: {prompt}" if system_prompt else prompt
                try:
                    res = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=contents
                    )
                except Exception:
                    res = client.models.generate_content(
                        model="gemini-1.5-flash",
                        contents=contents
                    )
                if res and res.text:
                    return {
                        "status": "success",
                        "provider": "Gemini Cloud",
                        "model": "gemini-flash",
                        "text": res.text.strip()
                    }
            except Exception as e:
                print(f"[SmartRouter] ⚠️ Gemini failed: {e}. Falling back to OpenRouter...")

        # 2. Secondary: OpenRouter API
        if has_net and openrouter_key and not openrouter_key.startswith("YOUR_"):
            try:
                from or_client import client as or_c
                text = or_c.chat(prompt, system=system_prompt or "You are Shrimati, an AI assistant.")
                if text:
                    return {
                        "status": "success",
                        "provider": "OpenRouter Cloud",
                        "model": "OpenRouter-Auto",
                        "text": text.strip()
                    }
            except Exception as e:
                print(f"[SmartRouter] ⚠️ OpenRouter failed: {e}. Falling back to Local Ollama...")

        # 3. Fallback: Local Ollama (Offline)
        if is_ollama_available():
            text = query_ollama(prompt, system_prompt=system_prompt)
            return {
                "status": "success",
                "provider": "Local Ollama (Offline)",
                "model": "local",
                "text": text
            }

        return {
            "status": "error",
            "provider": "None",
            "model": "none",
            "text": "[KANIX Router Error] Internet is offline and local Ollama is not running."
        }


_router_instance = SmartLLMRouter()

def route_llm_query(prompt: str, system_prompt: Optional[str] = None) -> Dict[str, Any]:
    return _router_instance.query(prompt, system_prompt)
