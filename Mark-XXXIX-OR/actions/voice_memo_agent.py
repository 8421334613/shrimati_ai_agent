import json
import os
import sys
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from or_client import client
from actions.telegram_bot import _get_telegram_config, send_telegram_message
from actions.calendar_agent import calendar_agent


def download_telegram_file(file_id: str, save_path: str = None) -> str:
    """Downloads a voice/audio file from Telegram Bot API."""
    token, _ = _get_telegram_config()
    if not token or not file_id:
        return ""

    try:
        url = f"https://api.telegram.org/bot{token}/getFile?file_id={file_id}"
        req = urllib.request.Request(url, headers={"User-Agent": "KANIX Voice Memo Agent"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            file_path_on_server = data.get("result", {}).get("file_path", "")

            if file_path_on_server:
                download_url = f"https://api.telegram.org/file/bot{token}/{file_path_on_server}"
                if not save_path:
                    ext = Path(file_path_on_server).suffix or ".ogg"
                    save_path = str(Path.home() / "Desktop" / f"kanix_voice_{int(time.time())}{ext}")

                with urllib.request.urlopen(download_url, timeout=30) as dl_resp:
                    with open(save_path, "wb") as f:
                        f.write(dl_resp.read())
                return save_path
    except Exception as e:
        print(f"[VoiceMemoAgent] Error downloading Telegram file: {e}")

    return ""


def parse_voice_text_to_tasks(transcript_text: str) -> dict:
    """Uses OpenRouter LLM to extract Summary, To-Do Tasks, and Calendar Meetings from transcript text."""
    prompt = (
        f"You are an AI Personal Assistant. Process this voice memo transcript:\n\n"
        f"Transcript: \"{transcript_text}\"\n\n"
        f"Extract structured information and return a JSON object with keys:\n"
        f"- summary (string, 1-2 sentence summary)\n"
        f"- to_do_items (list of strings for task checklist)\n"
        f"- calendar_events (list of objects with keys: 'title', 'date', 'time', 'description')\n"
        f"Use YYYY-MM-DD for dates (today is {time.strftime('%Y-%m-%d')})."
    )

    try:
        parsed = client.chat_json(prompt, system="Return ONLY valid JSON. No markdown commentary.")
        return parsed
    except Exception as e:
        print(f"[VoiceMemoAgent] LLM task parse error: {e}")

    return {
        "summary": transcript_text,
        "to_do_items": [transcript_text],
        "calendar_events": []
    }


def process_telegram_voice_memo(file_id: str, chat_id: str, transcript_override: str = None) -> str:
    """Downloads voice memo from Telegram, processes tasks, creates calendar entries, and replies to phone."""
    print(f"[VoiceMemoAgent] 🎙️ Processing Telegram voice memo (file_id: {file_id})...")
    
    transcript = transcript_override or ""
    if not transcript and file_id:
        local_audio_path = download_telegram_file(file_id)
        if local_audio_path:
            # If audio transcription is available, use file b64 or speech processing
            try:
                with open(local_audio_path, "rb") as f:
                    audio_b64 = client.vision_from_file(
                        prompt="Transcribe all spoken words in this voice memo audio file exactly.",
                        image_path=local_audio_path,
                        system="Return only the transcribed text."
                    )
                    transcript = audio_b64
            except Exception as e:
                print(f"[VoiceMemoAgent] Audio transcription note: {e}")

    if not transcript:
        transcript = "Voice memo received and recorded."

    parsed = parse_voice_text_to_tasks(transcript)
    summary = parsed.get("summary", transcript)
    todos = parsed.get("to_do_items", [])
    events = parsed.get("calendar_events", [])

    # Automatically add calendar events if extracted
    created_events = []
    for ev in events:
        try:
            res = calendar_agent({
                "action": "add",
                "title": ev.get("title", "Voice Note Meeting"),
                "date": ev.get("date", time.strftime("%Y-%m-%d")),
                "time": ev.get("time", "10:00"),
                "description": ev.get("description", summary)
            })
            created_events.append(ev.get("title"))
        except Exception:
            pass

    out_lines = [
        f"🎙️ *Voice Note Processed Successfully!*",
        f"\n📝 *Summary*: {summary}",
    ]

    if todos:
        out_lines.append("\n✅ *To-Do Action Checklist*:")
        for idx, t in enumerate(todos, 1):
            out_lines.append(f"  {idx}. {t}")

    if created_events:
        out_lines.append(f"\n📅 *Calendar Events Created*: {', '.join(created_events)}")

    reply_msg = "\n".join(out_lines)
    send_telegram_message(reply_msg, chat_id=chat_id)
    return reply_msg


if __name__ == "__main__":
    print("--- VoiceMemoAgent Self-Test ---")
    res = parse_voice_text_to_tasks("Kal subah 10 baje Rohit ke sath meeting hai aur presentation ready karni hai")
    print(json.dumps(res, indent=2))
