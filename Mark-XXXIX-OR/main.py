import sys
import os
import io
import socket

# Guarantee single instance running
_lock_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    _lock_socket.bind(("127.0.0.1", 65432))
except socket.error:
    # Another instance of KANIX AI is already active
    sys.exit(0)

# Safely handle stdout/stderr under pythonw.exe
if sys.stdout is None or not hasattr(sys.stdout, "buffer"):
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
else:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

if sys.stderr is None or not hasattr(sys.stderr, "buffer"):
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
else:
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import asyncio
import threading
import json
import traceback
from pathlib import Path

import sounddevice as sd
from google import genai
from google.genai import types
from ui import kanixUI
from memory.memory_manager import (
    load_memory, update_memory, format_memory_for_prompt,
    should_extract_memory, extract_memory
)

from actions.file_processor import file_processor
from actions.flight_finder     import flight_finder
from actions.train_agent        import train_agent
from actions.open_app          import open_app
from actions.weather_report    import weather_action
from actions.send_message      import send_message
from actions.send_email        import send_email, read_email_inbox
from actions.security_agent    import security_agent
from actions.sys_health_agent  import sys_health_agent
from actions.content_agent     import content_agent
from actions.job_apply_agent   import job_apply_agent
from actions.reminder          import reminder
from actions.computer_settings import computer_settings
from actions.screen_processor  import screen_process
from actions.youtube_video     import youtube_video
from actions.desktop           import desktop_control
from actions.browser_control   import browser_control
from actions.file_controller   import file_controller
from actions.code_helper       import code_helper
from actions.dev_agent         import dev_agent
from actions.web_search        import web_search as web_search_action
from actions.computer_control  import computer_control
from actions.game_updater      import game_updater
from actions.telegram_bot      import telegram_bot
from actions.rag_doc_agent     import rag_doc_agent
from actions.code_scanner_agent import code_scanner_agent
from actions.calendar_agent    import calendar_agent
from actions.morning_briefing  import morning_briefing
from actions.media_smart_home  import media_smart_home
from actions.hotel_finder      import hotel_finder
from actions.captcha_solver    import auto_fill_captcha
from actions.intruder_guard    import intruder_guard_action
from actions.price_tracker     import price_tracker_action


def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


BASE_DIR        = get_base_dir()
API_CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"
PROMPT_PATH     = BASE_DIR / "core" / "prompt.txt"
LIVE_MODEL          = "models/gemini-2.5-flash-native-audio-latest"
CHANNELS            = 1
SEND_SAMPLE_RATE    = 16000
RECEIVE_SAMPLE_RATE = 24000
CHUNK_SIZE          = 1024


def _get_api_key() -> str:
    with open(API_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)["gemini_api_key"]


def _load_system_prompt() -> str:
    try:
        return PROMPT_PATH.read_text(encoding="utf-8")
    except Exception:
        return (
            "You are Shrimati, created by Krushna malusare. "
            "Be concise, direct, and always use the provided tools to complete tasks. "
            "Never simulate or guess results — always call the appropriate tool."
        )
    
_last_memory_input = ""

def _update_memory_async(user_text: str, kanix_text: str) -> None:
    global _last_memory_input

    user_text   = (user_text   or "").strip()
    kanix_text = (kanix_text or "").strip()

    if len(user_text) < 5 or user_text == _last_memory_input:
        return
    _last_memory_input = user_text

    try:
        api_key = _get_api_key()
        if not should_extract_memory(user_text, kanix_text, api_key):
            return
        data = extract_memory(user_text, kanix_text, api_key)
        if data:
            update_memory(data)
            print(f"[Memory] ✅ {list(data.keys())}")
    except Exception as e:
        if "429" not in str(e):
            print(f"[Memory] ⚠️ {e}")

TOOL_DECLARATIONS = [
    {
        "name": "open_app",
        "description": (
            "Opens any application on the Windows computer. "
            "Use this whenever the user asks to open, launch, or start any app, "
            "website, or program. Always call this tool — never just say you opened it."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "app_name": {
                    "type": "STRING",
                    "description": "Exact name of the application (e.g. 'WhatsApp', 'Chrome', 'Spotify')"
                }
            },
            "required": ["app_name"]
        }
    },
    {
        "name": "web_search",
        "description": "Searches the web for any information.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query":  {"type": "STRING", "description": "Search query"},
                "mode":   {"type": "STRING", "description": "search (default) or compare"},
                "items":  {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Items to compare"},
                "aspect": {"type": "STRING", "description": "price | specs | reviews"}
            },
            "required": ["query"]
        }
    },
    {
        "name": "weather_report",
        "description": "Gives the weather report to user",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city": {"type": "STRING", "description": "City name"}
            },
            "required": ["city"]
        }
    },
    {
        "name": "send_message",
        "description": "Sends or replies to a text message via WhatsApp, Telegram, Instagram, or other messaging platform.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "receiver":     {"type": "STRING", "description": "Recipient contact name"},
                "message_text": {"type": "STRING", "description": "The message to send or reply"},
                "platform":     {"type": "STRING", "description": "Platform: WhatsApp, Telegram, Instagram, etc."},
                "action":       {"type": "STRING", "description": "send | reply (default: send)"}
            },
            "required": ["message_text", "platform"]
        }
    },
    {
        "name": "send_email",
        "description": "Sends or replies to an email via SMTP.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "to_email":        {"type": "STRING", "description": "Recipient email address"},
                "subject":         {"type": "STRING", "description": "Email subject line"},
                "body":            {"type": "STRING", "description": "Body text content of the email"},
                "reply_to_msg_id": {"type": "STRING", "description": "Optional original Message-ID if replying to an email thread"}
            },
            "required": ["to_email", "body"]
        }
    },
    {
        "name": "reminder",
        "description": "Sets a timed reminder using Windows Task Scheduler.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "date":    {"type": "STRING", "description": "Date in YYYY-MM-DD format"},
                "time":    {"type": "STRING", "description": "Time in HH:MM format (24h)"},
                "message": {"type": "STRING", "description": "Reminder message text"}
            },
            "required": ["date", "time", "message"]
        }
    },
    {
        "name": "youtube_video",
        "description": (
            "Controls YouTube. Use for: playing videos, summarizing a video's content, "
            "getting video info, or showing trending videos."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "play | summarize | get_info | trending (default: play)"},
                "query":  {"type": "STRING", "description": "Search query for play action"},
                "save":   {"type": "BOOLEAN", "description": "Save summary to Notepad (summarize only)"},
                "region": {"type": "STRING", "description": "Country code for trending e.g. TR, US"},
                "url":    {"type": "STRING", "description": "Video URL for get_info action"},
            },
            "required": []
        }
    },
    {
        "name": "screen_process",
        "description": (
            "Captures and analyzes the screen or webcam image. "
            "MUST be called when user asks what is on screen, what you see, "
            "analyze my screen, look at camera, etc. "
            "You have NO visual ability without this tool. "
            "After calling this tool, stay SILENT — the vision module speaks directly."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "angle": {"type": "STRING", "description": "'screen' to capture display, 'camera' for webcam. Default: 'screen'"},
                "text":  {"type": "STRING", "description": "The question or instruction about the captured image"}
            },
            "required": ["text"]
        }
    },
    {
        "name": "computer_settings",
        "description": (
            "Controls the computer: volume, brightness, window management, keyboard shortcuts, "
            "typing text on screen, closing apps, fullscreen, dark mode, WiFi, restart, shutdown, "
            "scrolling, tab management, zoom, screenshots, lock screen, refresh/reload page. "
            "Use for ANY single computer control command. NEVER route to agent_task."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "The action to perform"},
                "description": {"type": "STRING", "description": "Natural language description of what to do"},
                "value":       {"type": "STRING", "description": "Optional value: volume level, text to type, etc."}
            },
            "required": []
        }
    },
    {
        "name": "browser_control",
        "description": (
            "Controls the web browser. Use for: opening websites, searching the web, "
            "clicking elements, filling forms, scrolling, any web-based task."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "go_to | search | click | type | scroll | fill_form | smart_click | smart_type | get_text | press | close"},
                "url":         {"type": "STRING", "description": "URL for go_to action"},
                "query":       {"type": "STRING", "description": "Search query for search action"},
                "selector":    {"type": "STRING", "description": "CSS selector for click/type"},
                "text":        {"type": "STRING", "description": "Text to click or type"},
                "description": {"type": "STRING", "description": "Element description for smart_click/smart_type"},
                "direction":   {"type": "STRING", "description": "up or down for scroll"},
                "key":         {"type": "STRING", "description": "Key name for press action"},
                "incognito":   {"type": "BOOLEAN", "description": "Open in private/incognito mode"},
            },
            "required": ["action"]
        }
    },
    {
        "name": "file_controller",
        "description": "Manages files and folders: list, create, delete, move, copy, rename, read, write, find, disk usage.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "list | create_file | create_folder | delete | move | copy | rename | read | write | find | largest | disk_usage | organize_desktop | info"},
                "path":        {"type": "STRING", "description": "File/folder path or shortcut: desktop, downloads, documents, home"},
                "destination": {"type": "STRING", "description": "Destination path for move/copy"},
                "new_name":    {"type": "STRING", "description": "New name for rename"},
                "content":     {"type": "STRING", "description": "Content for create_file/write"},
                "name":        {"type": "STRING", "description": "File name to search for"},
                "extension":   {"type": "STRING", "description": "File extension to search (e.g. .pdf)"},
                "count":       {"type": "INTEGER", "description": "Number of results for largest"},
            },
            "required": ["action"]
        }
    },
    {
        "name": "desktop_control",
        "description": "Controls the desktop: wallpaper, organize, clean, list, stats.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "wallpaper | wallpaper_url | organize | clean | list | stats | task"},
                "path":   {"type": "STRING", "description": "Image path for wallpaper"},
                "url":    {"type": "STRING", "description": "Image URL for wallpaper_url"},
                "mode":   {"type": "STRING", "description": "by_type or by_date for organize"},
                "task":   {"type": "STRING", "description": "Natural language desktop task"},
            },
            "required": ["action"]
        }
    },
    {
        "name": "code_helper",
        "description": "Writes, edits, explains, runs, or builds code files.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "write | edit | explain | run | build | auto (default: auto)"},
                "description": {"type": "STRING", "description": "What the code should do or what change to make"},
                "language":    {"type": "STRING", "description": "Programming language (default: python)"},
                "output_path": {"type": "STRING", "description": "Where to save the file"},
                "file_path":   {"type": "STRING", "description": "Path to existing file for edit/explain/run/build"},
                "code":        {"type": "STRING", "description": "Raw code string for explain"},
                "args":        {"type": "STRING", "description": "CLI arguments for run/build"},
                "timeout":     {"type": "INTEGER", "description": "Execution timeout in seconds (default: 30)"},
            },
            "required": ["action"]
        }
    },
    {
        "name": "dev_agent",
        "description": "Builds complete multi-file projects from scratch: plans, writes files, installs deps, opens VSCode, runs and fixes errors.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "description":  {"type": "STRING", "description": "What the project should do"},
                "language":     {"type": "STRING", "description": "Programming language (default: python)"},
                "project_name": {"type": "STRING", "description": "Optional project folder name"},
                "timeout":      {"type": "INTEGER", "description": "Run timeout in seconds (default: 30)"},
            },
            "required": ["description"]
        }
    },
    {
        "name": "agent_task",
        "description": (
            "Executes complex multi-step tasks requiring multiple different tools. "
            "Examples: 'research X and save to file', 'find and organize files'. "
            "DO NOT use for single commands. NEVER use for Steam/Epic — use game_updater."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "goal":     {"type": "STRING", "description": "Complete description of what to accomplish"},
                "priority": {"type": "STRING", "description": "low | normal | high (default: normal)"}
            },
            "required": ["goal"]
        }
    },
    {
        "name": "computer_control",
        "description": "Direct computer control: type, click, hotkeys, scroll, move mouse, screenshots, find elements on screen.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "type | smart_type | click | double_click | right_click | hotkey | press | scroll | move | copy | paste | screenshot | wait | clear_field | focus_window | screen_find | screen_click | random_data | user_data"},
                "text":        {"type": "STRING", "description": "Text to type or paste"},
                "x":           {"type": "INTEGER", "description": "X coordinate"},
                "y":           {"type": "INTEGER", "description": "Y coordinate"},
                "keys":        {"type": "STRING", "description": "Key combination e.g. 'ctrl+c'"},
                "key":         {"type": "STRING", "description": "Single key e.g. 'enter'"},
                "direction":   {"type": "STRING", "description": "up | down | left | right"},
                "amount":      {"type": "INTEGER", "description": "Scroll amount (default: 3)"},
                "seconds":     {"type": "NUMBER",  "description": "Seconds to wait"},
                "title":       {"type": "STRING",  "description": "Window title for focus_window"},
                "description": {"type": "STRING",  "description": "Element description for screen_find/screen_click"},
                "type":        {"type": "STRING",  "description": "Data type for random_data"},
                "field":       {"type": "STRING",  "description": "Field for user_data: name|email|city"},
                "clear_first": {"type": "BOOLEAN", "description": "Clear field before typing (default: true)"},
                "path":        {"type": "STRING",  "description": "Save path for screenshot"},
            },
            "required": ["action"]
        }
    },
    {
        "name": "game_updater",
        "description": (
            "THE ONLY tool for ANY Steam or Epic Games request. "
            "Use for: installing, downloading, updating games, listing installed games, "
            "checking download status, scheduling updates. "
            "ALWAYS call directly for any Steam/Epic/game request. "
            "NEVER use agent_task, browser_control, or web_search for Steam/Epic."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":    {"type": "STRING",  "description": "update | install | list | download_status | schedule | cancel_schedule | schedule_status (default: update)"},
                "platform":  {"type": "STRING",  "description": "steam | epic | both (default: both)"},
                "game_name": {"type": "STRING",  "description": "Game name (partial match supported)"},
                "app_id":    {"type": "STRING",  "description": "Steam AppID for install (optional)"},
                "hour":      {"type": "INTEGER", "description": "Hour for scheduled update 0-23 (default: 3)"},
                "minute":    {"type": "INTEGER", "description": "Minute for scheduled update 0-59 (default: 0)"},
                "shutdown_when_done": {"type": "BOOLEAN", "description": "Shut down PC when download finishes"},
            },
            "required": []
        }
    },
    {
        "name": "flight_finder",
        "description": "Searches Google Flights and speaks the best options.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "origin":      {"type": "STRING",  "description": "Departure city or airport code"},
                "destination": {"type": "STRING",  "description": "Arrival city or airport code"},
                "date":        {"type": "STRING",  "description": "Departure date (any format)"},
                "return_date": {"type": "STRING",  "description": "Return date for round trips"},
                "passengers":  {"type": "INTEGER", "description": "Number of passengers (default: 1)"},
                "cabin":       {"type": "STRING",  "description": "economy | premium | business | first"},
                "save":        {"type": "BOOLEAN", "description": "Save results to Notepad"},
            },
            "required": ["origin", "destination", "date"]
        }
    },
    {
    "name": "file_processor",
    "description": (
        "Processes any file that the user has uploaded or dropped onto the interface. "
        "Use this when the user refers to an uploaded file and wants an action on it. "
        "Supports: images (describe/ocr/resize/compress/convert), "
        "PDFs (summarize/extract_text/to_word), "
        "Word docs & text files (summarize/fix/reformat/translate), "
        "CSV/Excel (analyze/stats/filter/sort/convert), "
        "JSON/XML (validate/format/analyze), "
        "code files (explain/review/fix/optimize/run/document/test), "
        "audio (transcribe/trim/convert/info), "
        "video (trim/extract_audio/extract_frame/compress/transcribe/info), "
        "archives (list/extract), "
        "presentations (summarize/extract_text). "
        "ALWAYS call this tool when a file has been uploaded and the user gives a command about it. "
        "If the user's command is ambiguous, pick the most logical action for that file type."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "file_path": {
                "type": "STRING",
                "description": "Full path to the uploaded file. Leave empty to use the currently uploaded file."
            },
            "action": {
                "type": "STRING",
                "description": (
                    "What to do with the file. Examples by type:\n"
                    "image: describe | ocr | resize | compress | convert | info\n"
                    "pdf: summarize | extract_text | to_word | info\n"
                    "docx/txt: summarize | fix | reformat | translate_hint | word_count | to_bullet\n"
                    "csv/excel: analyze | stats | filter | sort | convert | info\n"
                    "json: validate | format | analyze | to_csv\n"
                    "code: explain | review | fix | optimize | run | document | test\n"
                    "audio: transcribe | trim | convert | info\n"
                    "video: trim | extract_audio | extract_frame | compress | transcribe | info | convert\n"
                    "archive: list | extract\n"
                    "pptx: summarize | extract_text | analyze"
                )
            },
            "instruction": {
                "type": "STRING",
                "description": "Free-form instruction if action doesn't cover it. E.g. 'translate this to Turkish', 'find all email addresses'"
            },
            "format": {
                "type": "STRING",
                "description": "Target format for conversion. E.g. 'mp3', 'pdf', 'csv', 'png'"
            },
            "width":     {"type": "INTEGER", "description": "Target width for image resize"},
            "height":    {"type": "INTEGER", "description": "Target height for image resize"},
            "scale":     {"type": "NUMBER",  "description": "Scale factor for image resize (e.g. 0.5)"},
            "quality":   {"type": "INTEGER", "description": "Quality 1-100 for image/video compress"},
            "start":     {"type": "STRING",  "description": "Start time for trim: seconds or HH:MM:SS"},
            "end":       {"type": "STRING",  "description": "End time for trim: seconds or HH:MM:SS"},
            "timestamp": {"type": "STRING",  "description": "Timestamp for video frame extraction HH:MM:SS"},
            "column":    {"type": "STRING",  "description": "Column name for CSV filter/sort"},
            "value":     {"type": "STRING",  "description": "Filter value for CSV filter"},
            "condition": {"type": "STRING",  "description": "Filter condition: equals|contains|gt|lt"},
            "ascending": {"type": "BOOLEAN", "description": "Sort order for CSV sort (default: true)"},
            "save":      {"type": "BOOLEAN", "description": "Save result to file (default: true)"},
            "destination": {"type": "STRING", "description": "Output folder for archive extract"},
        },
        "required": []
    }
},
    {
    "name": "shutdown_kanix",
    "description": (
        "Shuts down the assistant completely. "
        "Call this when the user expresses intent to end the conversation, "
        "close the assistant, say goodbye, or stop Jarvis. "
        "The user can say this in ANY language."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    }
    },
    {
        "name": "save_memory",
        "description": (
            "Save an important personal fact about the user to long-term memory. "
            "Call this silently whenever the user reveals something worth remembering: "
            "name, age, city, job, preferences, hobbies, relationships, projects, or future plans. "
            "Do NOT call for: weather, reminders, searches, or one-time commands. "
            "Do NOT announce that you are saving — just call it silently. "
            "Values must be in English regardless of the conversation language."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "category": {
                    "type": "STRING",
                    "description": (
                        "identity — name, age, birthday, city, job, language, nationality | "
                        "preferences — favorite food/color/music/film/game/sport, hobbies | "
                        "projects — active projects, goals, things being built | "
                        "relationships — friends, family, partner, colleagues | "
                        "wishes — future plans, things to buy, travel dreams | "
                        "notes — habits, schedule, anything else worth remembering"
                    )
                },
                "key":   {"type": "STRING", "description": "Short snake_case key (e.g. name, favorite_food, sister_name)"},
                "value": {"type": "STRING", "description": "Concise value in English (e.g. Fatih, pizza, older sister)"},
            },
            "required": ["category", "key", "value"]
        }
    },
    {
        "name": "security_agent",
        "description": "Scans codebase or folder for security risks, API key leaks, hardcoded credentials, and unsafe code.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "target_path": {"type": "STRING", "description": "Optional folder path to audit scan"},
                "max_files":   {"type": "INTEGER", "description": "Max files to scan (default: 300)"}
            },
            "required": []
        }
    },
    {
        "name": "sys_health_agent",
        "description": "Monitors CPU/RAM/Disk metrics and cleans temporary junk files and pycache.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "status | clean_junk | top_processes (default: status)"},
                "count":  {"type": "INTEGER", "description": "Number of processes for top_processes (default: 5)"}
            },
            "required": []
        }
    },
    {
        "name": "content_agent",
        "description": "Generates structured YouTube scripts, LinkedIn posts, and professional email drafts.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "type":  {"type": "STRING", "description": "youtube_script | linkedin_post | email_draft"},
                "topic": {"type": "STRING", "description": "The topic or subject of the content"},
                "tone":  {"type": "STRING", "description": "Engaging | Professional | Casual | Energetic (default: Engaging)"},
                "save":  {"type": "BOOLEAN", "description": "Save content to Desktop/JarvisContent (default: true)"}
            },
            "required": ["type", "topic"]
        }
    },
    {
        "name": "job_apply_agent",
        "description": (
            "Autonomous Job Agent for job discovery, filtering, match score calculation, "
            "company research, resume tailoring, cover letter generation, application DB tracking, "
            "follow-up dates, interview prep, and strategy improvement. "
            "Pass query or job_title, location/locations, min_salary_lpa, experience_level, action."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query":            {"type": "STRING", "description": "Natural language request e.g. 'Find AI/ML fresher jobs in Pune, Hyderabad and remote, salary above ₹6 LPA'"},
                "job_title":        {"type": "STRING", "description": "Job title e.g. Python Developer, AI Engineer, ML Engineer"},
                "location":         {"type": "STRING", "description": "Comma-separated locations e.g. Pune, Hyderabad, Remote"},
                "min_salary_lpa":   {"type": "NUMBER", "description": "Minimum CTC salary in LPA e.g. 6.0"},
                "experience_level": {"type": "STRING", "description": "Fresher | Entry level | 0-2 years"},
                "action":           {"type": "STRING", "description": "full_pipeline | search_and_match | follow_up | interview_prep | analytics (default: full_pipeline)"},
                "job_id":           {"type": "INTEGER", "description": "Target job application ID for interview prep or status update"},
                "resume_path":      {"type": "STRING", "description": "Optional custom resume PDF path"},
                "phone":            {"type": "STRING", "description": "Optional candidate phone number"},
                "max_apply":        {"type": "INTEGER", "description": "Max number of jobs to process (default: 5)"}
            },
            "required": []
        }
    },
    {
        "name": "read_email_inbox",
        "description": "Reads unread inbox emails and generates/sends AI automated smart replies.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "read | reply (default: read)"},
                "limit":       {"type": "INTEGER", "description": "Max emails to fetch (default: 5)"},
                "auto_send":   {"type": "BOOLEAN", "description": "Automatically send AI generated replies (default: false)"},
                "instruction": {"type": "STRING", "description": "Optional custom instruction for email reply draft"}
            },
            "required": []
        }
    },
    {
        "name": "telegram_bot",
        "description": "Sends messages, photos/screenshots, or executes remote commands via Telegram bot.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "send_msg | send_screenshot | remote_command | status"},
                "text":   {"type": "STRING", "description": "Message text or remote command"}
            },
            "required": ["action"]
        }
    },
    {
        "name": "rag_doc_agent",
        "description": "Performs Document Q&A and semantic vector indexing over PDFs, Word docs, and text files.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":    {"type": "STRING", "description": "index | query | summarize"},
                "file_path": {"type": "STRING", "description": "Path to PDF, DOCX, or TXT file"},
                "question":  {"type": "STRING", "description": "Question to ask about document"}
            },
            "required": []
        }
    },
    {
        "name": "code_scanner",
        "description": "Scans code repositories for bugs, security risks, code smells, and provides AI refactor advice.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "scan | analyze | refactor"},
                "target_path": {"type": "STRING", "description": "Path to folder or file"},
                "max_files":   {"type": "INTEGER", "description": "Max files to scan (default: 50)"}
            },
            "required": []
        }
    },
    {
        "name": "calendar_agent",
        "description": "Manages calendar events, lists today's schedule, and sets meeting reminders.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "add | list | today"},
                "title":       {"type": "STRING", "description": "Event title"},
                "date":        {"type": "STRING", "description": "Date YYYY-MM-DD"},
                "time":        {"type": "STRING", "description": "Time HH:MM"},
                "description": {"type": "STRING", "description": "Optional description"}
            },
            "required": []
        }
    },
    {
        "name": "morning_briefing",
        "description": "Generates a 1-minute audio/text morning briefing with weather, calendar, news, and system stats.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "city": {"type": "STRING", "description": "City for weather report"}
            },
            "required": []
        }
    },
    {
        "name": "media_smart_home",
        "description": "Controls media playback (play/pause/skip/volume) and smart home lights/devices.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "category": {"type": "STRING", "description": "media | smart_home"},
                "action":   {"type": "STRING", "description": "play | pause | next | prev | volume_up | volume_down | turn_on | turn_off"},
                "device":   {"type": "STRING", "description": "Device name (e.g. light, fan, tv)"},
                "value":    {"type": "STRING", "description": "Optional brightness or volume level"}
            },
            "required": []
        }
    },
    {
        "name": "train_agent",
        "description": "Searches Indian Railway trains, checks PNR status, live running status, and automates reserved (3A, 2A, 1A, SL, CC) and unreserved general ticket booking.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":       {"type": "STRING", "description": "search | book | general | pnr | live_status"},
                "origin":       {"type": "STRING", "description": "Origin station (e.g. Mumbai, Dharmabad, DAB, PUNE)"},
                "destination":  {"type": "STRING", "description": "Destination station (e.g. Pune, Mudkhed, MUE, AWB)"},
                "date":         {"type": "STRING", "description": "Date YYYY-MM-DD or 'tomorrow'"},
                "train_number": {"type": "STRING", "description": "Train number (e.g. 17668, 12124)"},
                "class_type":   {"type": "STRING", "description": "Class: 3A | 2A | 1A | SL | CC | 2S | GENERAL | UTS"},
                "quota":        {"type": "STRING", "description": "Quota: GN (General) | TQ (Tatkal) | LD (Ladies)"},
                "pnr":          {"type": "STRING", "description": "10-digit PNR number"},
                "save":         {"type": "BOOLEAN", "description": "Save search/status report to Desktop"}
            },
            "required": []
        }
    },
    {
        "name": "hotel_finder",
        "description": "Searches top budget and best-rated hotels for a destination city and automates stay booking.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action":      {"type": "STRING", "description": "search | book"},
                "destination": {"type": "STRING", "description": "Destination city or hotel name (e.g. Goa, Pune, Jaipur)"},
                "checkin":     {"type": "STRING", "description": "Check-in date YYYY-MM-DD or 'tomorrow'"},
                "checkout":    {"type": "STRING", "description": "Check-out date YYYY-MM-DD"},
                "guests":      {"type": "INTEGER", "description": "Number of guests (default: 2)"},
                "hotel_name":  {"type": "STRING", "description": "Specific hotel name for booking"}
            },
            "required": []
        }
    },
]


class kanixLive :

    def __init__(self, ui: kanixUI):
        self.ui             = ui
        self.session        = None
        self.audio_in_queue = None
        self.out_queue      = None
        self._loop          = None
        self._is_speaking   = False
        self._speaking_lock = threading.Lock()
        self.ui.on_text_command = self._on_text_command
        self.wake_active    = False
        self.last_active_time = 0.0
        self.wake_words     = [
            "shrimati", "srimati", "shreemati", "shree", "श्रीमती",
            "shrimat", "shrimti", "shrimaty", "hey shrimati", "ok shrimati"
        ]

    def _on_text_command(self, text: str):
        import time
        self.wake_active = True
        self.last_active_time = time.time()
        if self._loop and self.session:
            try:
                asyncio.run_coroutine_threadsafe(
                    self.session.send_client_content(
                        turns={"parts": [{"text": text}]},
                        turn_complete=True
                    ),
                    self._loop
                )
                return
            except Exception as e:
                print(f"[JARVIS] Gemini live send failed: {e}, using fallback...")

        def _fallback():
            try:
                from core.smart_router import route_llm_query
                from core.tts_engine import speak_text
                self.ui.set_state("THINKING")
                res = route_llm_query(text, system_prompt=_load_system_prompt())
                reply = res.get("text", "Hello! How can I assist you?")
                self.ui.write_log(f"Shrimati: {reply}")
                self.ui.set_state("SPEAKING")
                speak_text(reply)
                self.ui.set_state("LISTENING")
            except Exception as e:
                print(f"[Fallback Error] {e}")
                self.ui.write_log("Shrimati: Hello! I am online and listening.")
                self.ui.set_state("LISTENING")

        threading.Thread(target=_fallback, daemon=True).start()

    def set_speaking(self, value: bool):
        with self._speaking_lock:
            self._is_speaking = value
        if value:
            self.ui.set_state("SPEAKING")
        elif not self.ui.muted:
            self.ui.set_state("LISTENING")

    def speak(self, text: str):
        import time
        self.wake_active = True
        self.last_active_time = time.time()
        if not self._loop or not self.session:
            return
        asyncio.run_coroutine_threadsafe(
            self.session.send_client_content(
                turns={"parts": [{"text": text}]},
                turn_complete=True
            ),
            self._loop
        )

    def speak_error(self, tool_name: str, error: str):
        short = str(error)[:120]
        self.ui.write_log(f"ERR: {tool_name} — {short}")
        self.speak(f"Sir, {tool_name} encountered an error. {short}")

    def _build_config(self) -> types.LiveConnectConfig:
        from datetime import datetime

        memory     = load_memory()
        mem_str    = format_memory_for_prompt(memory)
        sys_prompt = _load_system_prompt()

        now      = datetime.now()
        time_str = now.strftime("%A, %B %d, %Y — %I:%M %p")
        time_ctx = (
            f"[CURRENT DATE & TIME]\n"
            f"Right now it is: {time_str}\n"
            f"Use this to calculate exact times for reminders.\n\n"
        )

        wake_word_ctx = (
            "[WAKE WORD & ACTIVATION RULE]\n"
            "Your name is Shrimati (श्रीमती / Shrimati / Srimati / Shreemati / Shree).\n"
            "You are running as a background assistant like Google Assistant or Siri.\n"
            "CRITICAL: You MUST remain SILENT and NOT generate audio responses unless the user explicitly addresses you by name ('Shrimati', 'Hey Shrimati', 'Ok Shrimati', 'Shrimati ji', or 'Shree').\n"
            "If background noise, laptop startup sounds, ambient voices, or unaddressed conversations occur, DO NOT respond. Stay completely silent.\n\n"
        )

        parts = [time_ctx, wake_word_ctx]
        if mem_str:
            parts.append(mem_str)
        parts.append(sys_prompt)

        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            output_audio_transcription={},
            input_audio_transcription={},
            system_instruction="\n".join(parts),
            tools=[{"function_declarations": TOOL_DECLARATIONS}],
            session_resumption=types.SessionResumptionConfig(),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name="Aoede"
                    )
                )
            ),
        )

    async def _execute_tool(self, fc) -> types.FunctionResponse:
        name = fc.name
        args = dict(fc.args or {})

        print(f"[JARVIS] 🔧 {name}  {args}")
        self.ui.set_state("THINKING")
        if name == "save_memory":
            category = args.get("category", "notes")
            key      = args.get("key", "")
            value    = args.get("value", "")
            if key and value:
                update_memory({category: {key: {"value": value}}})
                print(f"[Memory] 💾 save_memory: {category}/{key} = {value}")
            if not self.ui.muted:
                self.ui.set_state("LISTENING")
            return types.FunctionResponse(
                id=fc.id, name=name,
                response={"result": "ok", "silent": True}
            )

        loop   = asyncio.get_event_loop()
        result = "Done."

        try:
            if name == "open_app":
                r = await loop.run_in_executor(None, lambda: open_app(parameters=args, response=None, player=self.ui))
                result = r or f"Opened {args.get('app_name')}."

            elif name == "weather_report":
                r = await loop.run_in_executor(None, lambda: weather_action(parameters=args, player=self.ui))
                result = r or "Weather delivered."

            elif name == "browser_control":
                r = await loop.run_in_executor(None, lambda: browser_control(parameters=args, player=self.ui))
                result = r or "Done."

            elif name == "file_controller":
                r = await loop.run_in_executor(None, lambda: file_controller(parameters=args, player=self.ui))
                result = r or "Done."

            elif name == "send_message":
                r = await loop.run_in_executor(None, lambda: send_message(parameters=args, response=None, player=self.ui, session_memory=None))
                result = r or f"Message processed for {args.get('receiver', 'contact')}."

            elif name == "send_email":
                r = await loop.run_in_executor(None, lambda: send_email(parameters=args, player=self.ui))
                result = r or f"Email process completed."

            elif name == "read_email_inbox":
                r = await loop.run_in_executor(None, lambda: read_email_inbox(parameters=args, player=self.ui, speak=self.speak))
                result = r or f"Email inbox action completed."

            elif name == "reminder":
                r = await loop.run_in_executor(None, lambda: reminder(parameters=args, response=None, player=self.ui))
                result = r or "Reminder set."

            elif name == "youtube_video":
                r = await loop.run_in_executor(None, lambda: youtube_video(parameters=args, response=None, player=self.ui))
                result = r or "Done."
            elif name == "file_processor":
                if not args.get("file_path") and self.ui.current_file:
                    args["file_path"] = self.ui.current_file
                r = await loop.run_in_executor(
                    None,
                    lambda: file_processor(parameters=args, player=self.ui, speak=self.speak)
                )
                result = r or "Done."


            elif name == "screen_process":
                threading.Thread(
                    target=screen_process,
                    kwargs={"parameters": args, "response": None,
                            "player": self.ui, "session_memory": None},
                    daemon=True
                ).start()
                result = "Vision module activated. Stay completely silent — vision module will speak directly."

            elif name == "computer_settings":
                r = await loop.run_in_executor(None, lambda: computer_settings(parameters=args, response=None, player=self.ui))
                result = r or "Done."

            elif name == "desktop_control":
                r = await loop.run_in_executor(None, lambda: desktop_control(parameters=args, player=self.ui))
                result = r or "Done."

            elif name == "code_helper":
                r = await loop.run_in_executor(None, lambda: code_helper(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Done."

            elif name == "dev_agent":
                r = await loop.run_in_executor(None, lambda: dev_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Done."

            elif name == "job_apply_agent":
                r = await loop.run_in_executor(None, lambda: job_apply_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Job application action completed."

            elif name == "agent_task":
                from agent.task_queue import get_queue, TaskPriority
                priority_map = {"low": TaskPriority.LOW, "normal": TaskPriority.NORMAL, "high": TaskPriority.HIGH}
                priority = priority_map.get(args.get("priority", "normal").lower(), TaskPriority.NORMAL)
                task_id  = get_queue().submit(goal=args.get("goal", ""), priority=priority, speak=self.speak)
                result   = f"Task started (ID: {task_id})."

            elif name == "web_search":
                r = await loop.run_in_executor(None, lambda: web_search_action(parameters=args, player=self.ui))
                result = r or "Done."

            elif name == "computer_control":
                r = await loop.run_in_executor(None, lambda: computer_control(parameters=args, player=self.ui))
                result = r or "Done."

            elif name == "game_updater":
                r = await loop.run_in_executor(None, lambda: game_updater(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Done."

            elif name == "flight_finder":
                r = await loop.run_in_executor(None, lambda: flight_finder(parameters=args, player=self.ui))
                result = r or "Done."

            elif name == "train_agent":
                r = await loop.run_in_executor(None, lambda: train_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Train action completed."

            elif name == "hotel_finder":
                r = await loop.run_in_executor(None, lambda: hotel_finder(data=args))
                result = r or "Hotel action completed."

            elif name == "security_agent":
                r = await loop.run_in_executor(None, lambda: security_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Security scan completed."

            elif name == "sys_health_agent":
                r = await loop.run_in_executor(None, lambda: sys_health_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "System health action completed."

            elif name == "content_agent":
                r = await loop.run_in_executor(None, lambda: content_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Content generation completed."

            elif name == "telegram_bot":
                r = await loop.run_in_executor(None, lambda: telegram_bot(parameters=args, player=self.ui))
                result = r or "Telegram action completed."

            elif name == "rag_doc_agent":
                r = await loop.run_in_executor(None, lambda: rag_doc_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "RAG Document action completed."

            elif name == "code_scanner":
                r = await loop.run_in_executor(None, lambda: code_scanner_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Code scan completed."

            elif name == "calendar_agent":
                r = await loop.run_in_executor(None, lambda: calendar_agent(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Calendar action completed."

            elif name == "morning_briefing":
                r = await loop.run_in_executor(None, lambda: morning_briefing(parameters=args, player=self.ui, speak=self.speak))
                result = r or "Morning briefing delivered."

            elif name == "media_smart_home":
                r = await loop.run_in_executor(None, lambda: media_smart_home(parameters=args, player=self.ui))
                result = r or "Media/Smart Home action completed."
            elif name == "shutdown_kanix":
                self.ui.write_log("SYS: Shutdown requested.")
                self.speak("Goodbye, sir.")

                def _shutdown():
                    import time, sys, os
                    time.sleep(1)
                    os._exit(0)

                threading.Thread(target=_shutdown, daemon=True).start()
            else:
                result = f"Unknown tool: {name}"

        except Exception as e:
            result = f"Tool '{name}' failed: {e}"
            traceback.print_exc()
            self.speak_error(name, e)

        if not self.ui.muted:
            self.ui.set_state("LISTENING")

        print(f"[JARVIS] 📤 {name} → {str(result)[:80]}")

        return types.FunctionResponse(
            id=fc.id, name=name,
            response={"result": result}
        )

    async def _send_realtime(self):
        while True:
            msg = await self.out_queue.get()
            await self.session.send_realtime_input(media=msg)

    async def _listen_audio(self):
        print("[JARVIS] 🎤 Mic started")
        loop = asyncio.get_event_loop()

        def callback(indata, frames, time_info, status):
            with self._speaking_lock:
                jarvis_speaking = self._is_speaking
            if not jarvis_speaking and not self.ui.muted:
                data = indata.tobytes()
                try:
                    self.out_queue.put_nowait({"data": data, "mime_type": "audio/pcm"})
                except Exception:
                    pass

        try:
            with sd.InputStream(
                samplerate=SEND_SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=CHUNK_SIZE,
                callback=callback,
            ):
                print("[JARVIS] 🎤 Mic stream open")
                while True:
                    await asyncio.sleep(0.1)
        except Exception as e:
            print(f"[JARVIS] ❌ Mic: {e}")
            raise

    async def _receive_audio(self):
        import time
        print("[JARVIS] 👂 Recv started (Wake-Word Mode)")
        out_buf, in_buf = [], []

        try:
            while True:
                async for response in self.session.receive():

                    if response.data:
                        now = time.time()
                        if self.wake_active and (now - self.last_active_time < 30.0):
                            self.audio_in_queue.put_nowait(response.data)

                    if response.server_content:
                        sc = response.server_content

                        if sc.output_transcription and sc.output_transcription.text:
                            txt = sc.output_transcription.text.strip()
                            if txt:
                                out_buf.append(txt)
                            if self.wake_active:
                                self.set_speaking(True)

                        if sc.input_transcription and sc.input_transcription.text:
                            txt = sc.input_transcription.text.strip()
                            if txt:
                                in_buf.append(txt)
                                txt_lower = txt.lower()
                                if any(w in txt_lower for w in self.wake_words):
                                    self.wake_active = True
                                    self.last_active_time = time.time()
                                    print(f"[WAKE WORD] 🎯 Activated by speech: '{txt}'")

                        if sc.turn_complete:
                            self.set_speaking(False)

                            full_in = " ".join(in_buf).strip()
                            if full_in:
                                if any(w in full_in.lower() for w in self.wake_words):
                                    self.wake_active = True
                                    self.last_active_time = time.time()

                                if self.wake_active:
                                    self.ui.write_log(f"You: {full_in}")
                            in_buf = []

                            full_out = " ".join(out_buf).strip()
                            if full_out:
                                if self.wake_active:
                                    self.ui.write_log(f"Shrimati: {full_out}")
                            out_buf = []

                            if full_in and len(full_in) > 5 and self.wake_active:
                                threading.Thread(
                                    target=_update_memory_async,
                                    args=(full_in, full_out),
                                    daemon=True
                                ).start()

                            if time.time() - self.last_active_time > 30.0:
                                self.wake_active = False

                    if response.tool_call:
                        self.wake_active = True
                        self.last_active_time = time.time()
                        fn_responses = []
                        for fc in response.tool_call.function_calls:
                            print(f"[JARVIS] 📞 {fc.name}")
                            fr = await self._execute_tool(fc)
                            fn_responses.append(fr)
                        await self.session.send_tool_response(
                            function_responses=fn_responses
                        )

        except Exception as e:
            print(f"[JARVIS] ❌ Recv: {e}")
            traceback.print_exc()
            raise

    async def _play_audio(self):
        print("[JARVIS] 🔊 Play started")
        loop = asyncio.get_event_loop()

        stream = sd.RawOutputStream(
            samplerate=RECEIVE_SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=CHUNK_SIZE,
        )
        stream.start()
        try:
            while True:
                chunk = await self.audio_in_queue.get()
                self.set_speaking(True)
                await asyncio.to_thread(stream.write, chunk)
                if self.audio_in_queue.empty():
                    await asyncio.sleep(0.05)
                    if self.audio_in_queue.empty():
                        self.set_speaking(False)
        except Exception as e:
            print(f"[JARVIS] ❌ Play: {e}")
            raise
        finally:
            self.set_speaking(False)
            stream.stop()
            stream.close()

    async def run(self):
        client = genai.Client(
            api_key=_get_api_key(),
            http_options={"api_version": "v1beta"}
        )

        while True:
            try:
                print("[JARVIS] 🔌 Connecting...")
                self.ui.set_state("THINKING")
                config = self._build_config()

                async with (
                    client.aio.live.connect(model=LIVE_MODEL, config=config) as session,
                    asyncio.TaskGroup() as tg,
                ):
                    self.session        = session
                    self._loop          = asyncio.get_event_loop()
                    self.audio_in_queue = asyncio.Queue()
                    self.out_queue      = asyncio.Queue(maxsize=10)

                    print("[JARVIS] ✅ Connected.")
                    self.ui.set_state("LISTENING")
                    self.ui.write_log("SYS: SHRIMATI online.")

                    tg.create_task(self._send_realtime())
                    tg.create_task(self._listen_audio())
                    tg.create_task(self._receive_audio())
                    tg.create_task(self._play_audio())
                    
            except Exception as e:
                print(f"[JARVIS] ⚠️ {e}")
                traceback.print_exc()

            self.set_speaking(False)
            self.ui.set_state("THINKING")
            print("[JARVIS] 🔄 Reconnecting in 3s...")
            await asyncio.sleep(3)

def main():
    ui = kanixUI("face.png")

    def runner():
        ui.wait_for_api_key()
        try:
            from actions.telegram_bot import start_telegram_polling
            start_telegram_polling()
        except Exception as tg_err:
            print(f"[JARVIS] Telegram listener init note: {tg_err}")

        jarvis = kanixLive (ui)
        try:
            asyncio.run(jarvis.run())
        except KeyboardInterrupt:
            print("\n🔴 Shutting down...")

    threading.Thread(target=runner, daemon=True).start()
    ui.root.mainloop()


if __name__ == "__main__":
    main()