"""
actions/calendar_agent.py — Calendar Sync & Event Management for KANIX AI Base

Provides local & synced calendar event management:
- Create event / meeting reminder
- List upcoming events for today or specified date range
- Export / import iCal (.ics) format
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional

def _get_calendar_db_path() -> Path:
    base_dir = Path(__file__).resolve().parent.parent
    return base_dir / "memory" / "calendar_store.json"


def load_events() -> List[Dict[str, Any]]:
    db_path = _get_calendar_db_path()
    if db_path.exists():
        try:
            with open(db_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_events(events: List[Dict[str, Any]]):
    db_path = _get_calendar_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with open(db_path, "w", encoding="utf-8") as f:
        json.dump(events, f, indent=2, ensure_ascii=False)


def add_event(title: str, date_str: str, time_str: str = "10:00", description: str = "") -> str:
    """Adds an event to calendar store."""
    events = load_events()
    event_id = f"evt_{int(datetime.now().timestamp())}"
    
    new_evt = {
        "id": event_id,
        "title": title.strip(),
        "date": date_str.strip(),
        "time": time_str.strip(),
        "description": description.strip(),
        "created_at": datetime.now().isoformat()
    }
    
    events.append(new_evt)
    save_events(events)
    return f"[Calendar] Event '{title}' scheduled for {date_str} at {time_str}."


def get_upcoming_events(days: int = 1, date_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieves upcoming events from calendar store."""
    events = load_events()
    if not events:
        return []

    target_date = date_filter or datetime.now().strftime("%Y-%m-%d")
    matched = []

    for evt in events:
        evt_date = evt.get("date", "")
        if date_filter:
            if evt_date == target_date:
                matched.append(evt)
        else:
            matched.append(evt)

    matched.sort(key=lambda x: (x.get("date", ""), x.get("time", "")))
    return matched


def calendar_agent(parameters: dict, player=None, speak=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        action: add | list | today
        title: Event title
        date: YYYY-MM-DD
        time: HH:MM
        description: optional description
    """
    params = parameters or {}
    action = params.get("action", "list").lower().strip()
    title = params.get("title", "")
    date_str = params.get("date", datetime.now().strftime("%Y-%m-%d"))
    time_str = params.get("time", "10:00")
    description = params.get("description", "")

    if action == "add":
        if not title:
            return "Please provide an event title."
        res = add_event(title, date_str, time_str, description)
        if player: player.write_log(f"[Calendar] {res}")
        if speak: speak(f"Scheduled event {title} for {date_str}.")
        return res

    elif action == "today":
        events = get_upcoming_events(date_filter=datetime.now().strftime("%Y-%m-%d"))
        if not events:
            res = "No calendar events scheduled for today."
        else:
            res = "[Today's Schedule]\n" + "\n".join([f"- [{e['time']}] {e['title']}" for e in events])
        if player: player.write_log(f"[Calendar] Today: {len(events)} events")
        if speak: speak(res)
        return res

    else:
        events = get_upcoming_events()
        if not events:
            res = "No upcoming calendar events found."
        else:
            res = "[Upcoming Calendar Events]\n" + "\n".join([f"- {e['date']} [{e['time']}] {e['title']}" for e in events[:5]])
        if player: player.write_log(f"[Calendar] Listed {len(events)} events")
        return res
