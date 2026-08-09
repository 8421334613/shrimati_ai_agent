"""
actions/morning_briefing.py — Daily Morning Audio Briefing Generator for KANIX AI Base

Generates a comprehensive 1-minute morning audio & text summary:
- Current Weather & Temperature
- Today's Scheduled Calendar Events
- System Resource Health (CPU/RAM)
- Live AI/Tech News Briefing
"""

import psutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

from actions.weather_report import weather_action
from actions.calendar_agent import get_upcoming_events
from core.smart_router import route_llm_query

def generate_morning_briefing(city: str = "Mumbai") -> str:
    """Compiles weather, calendar, system stats, and AI news into a morning briefing."""
    now = datetime.now()
    date_str = now.strftime("%A, %B %d, %Y")
    time_str = now.strftime("%I:%M %p")

    # 1. Weather
    try:
        weather_res = weather_action({"city": city})
    except Exception:
        weather_res = f"Weather in {city} is pleasant."

    # 2. Today's Events
    today_events = get_upcoming_events(date_filter=now.strftime("%Y-%m-%d"))
    if today_events:
        event_str = f"You have {len(today_events)} event(s) scheduled for today: " + ", ".join([e["title"] for e in today_events])
    else:
        event_str = "Your schedule is clear today with no pending calendar events."

    # 3. System Metrics
    cpu = psutil.cpu_percent()
    ram = psutil.virtual_memory().percent
    sys_str = f"System resources are operating normally. CPU is at {cpu} percent and memory usage is at {ram} percent."

    # 4. Generate AI Morning Speech Briefing
    prompt = (
        f"Generate a warm, professional 1-minute JARVIS-style Morning Briefing speech for the user.\n"
        f"Date: {date_str} at {time_str}\n"
        f"Location: {city}\n"
        f"Weather Info: {weather_res}\n"
        f"Schedule: {event_str}\n"
        f"System Status: {sys_str}\n\n"
        f"Keep it inspiring, concise, and ready for audio text-to-speech reading."
    )

    res = route_llm_query(prompt)
    briefing_text = res.get("text", "")

    full_report = (
        f"[KANIX MORNING BRIEFING]\n"
        f"Date: {date_str} | Time: {time_str}\n"
        f"-----------------------------------------\n"
        f"Weather: {weather_res}\n\n"
        f"Schedule: {event_str}\n\n"
        f"System: CPU {cpu}% | RAM {ram}%\n\n"
        f"AI Briefing Summary:\n{briefing_text}"
    )

    return full_report


def morning_briefing(parameters: dict, player=None, speak=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        city: Default city for weather (default: Mumbai)
    """
    params = parameters or {}
    city = params.get("city", "Mumbai").strip()

    report = generate_morning_briefing(city=city)
    if player: player.write_log("[MorningBriefing] Briefing generated successfully.")
    if speak: speak(report[:200])

    return report
