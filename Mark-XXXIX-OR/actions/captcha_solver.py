import base64
import re
import sys
import tempfile
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from or_client import client as openrouter_client

def solve_captcha_image_b64(image_b64: str, mime: str = "image/png") -> str:
    """Uses OpenRouter Vision model to extract CAPTCHA characters from base64 image."""
    prompt = (
        "You are an expert OCR tool specializing in breaking visual captchas. "
        "Examine this captcha image carefully. Extract all numbers and letters. "
        "Return ONLY the exact captcha characters with correct case. "
        "No spaces, no explanation, no markdown formatting."
    )
    system = "Return ONLY the raw captcha text characters. Absolutely no other words."

    try:
        raw_text = openrouter_client.vision(
            prompt=prompt,
            image_b64=image_b64,
            mime=mime,
            system=system,
            max_tokens=64
        )
        # Clean response
        clean = re.sub(r'[^a-zA-Z0-9]', '', raw_text.strip())
        print(f"[CaptchaSolver] 👁️ Vision OCR Solved CAPTCHA: '{clean}' (Raw: '{raw_text}')")
        return clean
    except Exception as e:
        print(f"[CaptchaSolver] ⚠️ Vision model CAPTCHA error: {e}")
        return ""


def solve_captcha_from_element(page, element_or_selector) -> str:
    """Takes a Playwright element or selector, captures screenshot, and returns solved CAPTCHA text."""
    try:
        el = None
        if isinstance(element_or_selector, str):
            el = page.query_selector(element_or_selector)
        else:
            el = element_or_selector

        if not el or not el.is_visible():
            return ""

        screenshot_bytes = el.screenshot()
        b64_str = base64.b64encode(screenshot_bytes).decode("utf-8")
        return solve_captcha_image_b64(b64_str)
    except Exception as e:
        print(f"[CaptchaSolver] ⚠️ Element screenshot error: {e}")
        return ""


def auto_fill_captcha(page, img_selector: str, input_selector: str) -> bool:
    """Locates CAPTCHA image element, solves text via Vision OCR, and auto-fills into input field."""
    try:
        img_el = page.query_selector(img_selector)
        input_el = page.query_selector(input_selector)

        if not img_el or not input_el or not img_el.is_visible() or not input_el.is_visible():
            return False

        solved_text = solve_captcha_from_element(page, img_el)
        if solved_text:
            input_el.focus()
            try:
                input_el.click(force=True)
            except Exception:
                pass
            input_el.fill("")
            input_el.type(solved_text, delay=60)
            print(f"[CaptchaSolver] ✅ Auto-filled CAPTCHA text: '{solved_text}' into field: {input_selector}")
            return True
    except Exception as e:
        print(f"[CaptchaSolver] ⚠️ Auto-fill CAPTCHA failed: {e}")
    return False


if __name__ == "__main__":
    print("--- CaptchaSolver Self-Test ---")
    print("Module loaded successfully.")
