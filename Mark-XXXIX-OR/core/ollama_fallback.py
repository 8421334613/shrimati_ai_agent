"""
ollama_fallback.py — Offline Local LLM Fallback Handler for KANIX AI Base

Provides local offline inference using Ollama (Llama 3, Qwen 2.5, DeepSeek R1, Mistral)
when cloud APIs (Gemini/OpenRouter) hit rate limits or when offline.
"""

import json
import urllib.request
import urllib.error

OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3"


def is_ollama_available() -> bool:
    """Checks if local Ollama server is running."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/version", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def get_available_models() -> list[str]:
    """Retrieves list of locally installed Ollama models."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=2) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return [m["name"] for m in data.get("models", [])]
    except Exception:
        pass
    return []


def query_ollama(prompt: str, model: str = None, system_prompt: str = None) -> str:
    """Queries local Ollama instance for completion."""
    if not is_ollama_available():
        return "[Ollama Offline] Local Ollama service is not running on http://localhost:11434."

    available = get_available_models()
    if not available:
        return "[Ollama Offline] No local models found. Run: 'ollama pull llama3' or 'ollama pull qwen2.5'."

    if not model:
        selected_model = next((m for m in available if "3b" in m or "instruct" in m), available[0])
    else:
        selected_model = model

    payload = {
        "model": selected_model,
        "prompt": prompt,
        "stream": False
    }

    if system_prompt:
        payload["system"] = system_prompt

    try:
        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{OLLAMA_BASE_URL}/api/generate",
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result.get("response", "").strip()
    except urllib.error.URLError as e:
        return f"[Ollama Error] Connection failed: {e}"
    except Exception as e:
        return f"[Ollama Error] Generation failed: {e}"


if __name__ == "__main__":
    print(f"Ollama Available: {is_ollama_available()}")
    print(f"Available Models: {get_available_models()}")
