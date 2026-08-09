# actions/train_agent.py
"""
Train Agent for KANIX AI API Base
Automates searching for trains, checking seat availability, booking train tickets,
tracking live train running status, and checking PNR status using Playwright and web scrapers.
"""

import os
import io
import re
import sys
import time
import json
import subprocess
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "buffer"):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from config import is_windows, is_mac, is_linux
from memory.memory_manager import load_memory


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = get_base_dir()


_STATION_CODES = {
    "mumbai": "CSMT", "mumbai central": "MMCT", "csmt": "CSMT", "bandra": "BDTS",
    "delhi": "NDLS", "new delhi": "NDLS", "old delhi": "DLI", "nizamuddin": "NZM",
    "pune": "PUNE", "aurangabad": "AWB", "chhatrapati sambhajinagar": "AWB", "jalna": "J",
    "dharmabad": "DAB", "dab": "DAB", "dharmbad": "DAB",
    "nanded": "NED", "hazur sahib nanded": "NED", "ned": "NED",
    "mudkhed": "MUE", "mue": "MUE",
    "nizamabad": "NZB", "parbhani": "PBN", "kacheguda": "KCG",
    "ahmedabad": "ADI", "surat": "ST", "nagpur": "NGP", "nashik": "NK",
    "kolkata": "HWH", "howrah": "HWH", "sealdah": "SDAH", "chennai": "MAS",
    "bengaluru": "SBC", "bangalore": "SBC", "hyderabad": "HYB", "secunderabad": "SC",
    "goa": "MAO", "madgaon": "MAO", "jaipur": "JP", "lucknow": "LKO", "kanpur": "CNB",
    "patna": "PNBE", "varanasi": "BSB", "indore": "INDB", "bhopal": "BPL",
}


def _normalise_station(raw: str) -> str:
    if not raw:
        return ""
    # Check for code inside parentheses e.g. "Dharmabad (DAB)" -> "DAB"
    code_match = re.search(r"\(([A-Z]{3,4})\)", raw)
    if code_match:
        return code_match.group(1)
    
    cleaned = raw.strip().lower()
    for key, val in _STATION_CODES.items():
        if key in cleaned:
            return val
    return _STATION_CODES.get(cleaned, raw.strip().upper())


def _get_default_passenger_info() -> tuple[list[dict], str, str]:
    """Reads passenger info and default home/destination stations from long-term memory."""
    memory = load_memory()
    identity = memory.get("identity", {})
    notes = memory.get("notes", {})
    prefs = memory.get("preferences", {})

    name = identity.get("name", {}).get("value", "Bharat Sambhajirao Sakhare")
    age = identity.get("age", {}).get("value", "23")
    gender = identity.get("gender", {}).get("value", "M")
    berth = prefs.get("berth_preference", {}).get("value", "Upper")
    aadhaar = identity.get("aadhaar", {}).get("value", "")
    phone = identity.get("phone", {}).get("value", "")

    home_stn = identity.get("home_station", {}).get("value", "") or identity.get("city", {}).get("value", "") or "Dharmabad"
    freq_dest = prefs.get("frequent_destination", {}).get("value", "") or "AWB"

    pax = [{"name": name, "age": age, "gender": gender, "berth": berth, "aadhaar": aadhaar, "phone": phone}]
    return pax, home_stn, freq_dest


def _parse_date(raw: str) -> datetime:
    if not raw or not raw.strip():
        return datetime.now() + timedelta(days=1)
    
    raw = raw.strip()
    lower = raw.lower()
    today = datetime.now()

    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        try:
            return datetime.strptime(raw, "%Y-%m-%d")
        except ValueError:
            pass

    for fmt in ("%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            pass

    if "today" in lower or "aaj" in lower:
        return today
    if "tomorrow" in lower or "kal" in lower:
        return today + timedelta(days=1)

    try:
        from or_client import client
        result = client.chat(
            f"Today is {today.strftime('%Y-%m-%d')}. "
            f"Convert this date expression to YYYY-MM-DD: '{raw}'. "
            f"Return ONLY the date string, nothing else.",
            system="You are a date converter. Return only YYYY-MM-DD."
        )
        result = result.strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", result):
            return datetime.strptime(result, "%Y-%m-%d")
    except Exception:
        pass

    return today + timedelta(days=1)


def _launch_chrome_browser(p, headless=False):
    """Launches Google Chrome browser (or fallback Chromium)."""
    try:
        return p.chromium.launch(channel="chrome", headless=headless, args=["--start-maximized"])
    except Exception:
        return p.chromium.launch(headless=headless, args=["--start-maximized"])


def _search_trains_playwright(origin: str, destination: str, date_dt: datetime) -> tuple[list[dict], str]:
    from playwright.sync_api import sync_playwright

    from_stn = _normalise_station(origin)
    to_stn = _normalise_station(destination)
    date_str_ddmmyyyy = date_dt.strftime("%d-%m-%Y")
    date_str_yyyymmdd = date_dt.strftime("%Y%m%d")

    url = f"https://www.confirmtkt.com/rrs/trains/from/{from_stn}/to/{to_stn}/{date_str_ddmmyyyy}"
    alt_url = f"https://www.ixigo.com/trains/search?from={from_stn}&to={to_stn}&date={date_str_yyyymmdd}"

    trains = []

    print(f"[TrainAgent] 🌐 Searching trains: {from_stn} → {to_stn} on {date_str_ddmmyyyy}")
    print(f"[TrainAgent] 🔗 URL: {url}")

    try:
        with sync_playwright() as p:
            browser = _launch_chrome_browser(p, headless=False)
            context = browser.new_context(no_viewport=True)
            page = context.new_page()

            page.goto(url, timeout=30000, wait_until="domcontentloaded")
            time.sleep(4)

            page_text = page.evaluate("document.body.innerText")

            if len(page_text) < 300 or "No Trains Found" in page_text:
                print(f"[TrainAgent] 🔄 Trying fallback URL: {alt_url}")
                page.goto(alt_url, timeout=30000, wait_until="domcontentloaded")
                time.sleep(5)
                page_text = page.evaluate("document.body.innerText")
                url = alt_url

            browser.close()

        try:
            from or_client import client
            prompt = (
                f"Extract train options from {origin} ({from_stn}) to {destination} ({to_stn}) "
                f"on {date_str_ddmmyyyy} from this web text:\n\n{page_text[:12000]}\n\n"
                f"Return a JSON array of up to 6 train objects:\n"
                f'[{{"train_number":"12124","train_name":"Deccan Queen","departure":"07:15","arrival":"10:25",'
                f'"duration":"03h 10m","classes":["CC","2S"],"fare":"₹350","availability":"AVAILABLE-0042"}}]\n'
                f"If no trains are listed, return: []"
            )
            parsed = client.chat_json(prompt, system="Return only valid JSON array. No markdown, no extra commentary.")
            if isinstance(parsed, list):
                trains = parsed
        except Exception as e:
            print(f"[TrainAgent] ⚠️ LLM parsing error: {e}")

    except Exception as e:
        print(f"[TrainAgent] ❌ Browser search failed: {e}")

    return trains, url


def _launch_and_fill_irctc(irctc_url: str, from_stn: str, to_stn: str, irctc_user: str, irctc_pass: str):
    try:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        browser = _launch_chrome_browser(p, headless=False)
        context = browser.new_context(no_viewport=True)
        page = context.new_page()

        page.goto(irctc_url, timeout=45000, wait_until="domcontentloaded")
        time.sleep(3)

        page.keyboard.press("Escape")
        time.sleep(1)

        # Auto-fill stations
        inputs = page.query_selector_all("p-autocomplete input")
        if len(inputs) >= 2:
            inputs[0].fill(from_stn)
            time.sleep(1)
            page.keyboard.press("Enter")
            inputs[1].fill(to_stn)
            time.sleep(1)
            page.keyboard.press("Enter")

        # Try auto-opening IRCTC login dialog and filling credentials
        try:
            login_link = page.query_selector("a.loginText")
            if login_link:
                login_link.click()
                time.sleep(2)
                u_field = page.query_selector("input[formcontrolname='userId']")
                if u_field and irctc_user:
                    u_field.fill(irctc_user)
                p_field = page.query_selector("input[formcontrolname='password']")
                if p_field and irctc_pass:
                    p_field.fill(irctc_pass)
        except Exception as login_err:
            print(f"[TrainAgent] Login pre-fill note: {login_err}")

        # Click search trains button
        search_btn = page.query_selector("button.search_btn, button[type='submit']")
        if search_btn:
            search_btn.click()

        # Keep browser active for 15 minutes
        for _ in range(900):
            time.sleep(1)
            if page.is_closed():
                break
    except Exception as e:
        print(f"[TrainAgent] Background IRCTC browser note: {e}")


def _book_train_ticket_playwright(
    train_number: str,
    origin: str,
    destination: str,
    date_dt: datetime,
    class_type: str = "3A",
    passengers: list[dict] = None
) -> str:
    import threading

    from_stn = _normalise_station(origin)
    to_stn = _normalise_station(destination)
    date_str = date_dt.strftime("%d-%m-%Y")
    irctc_url = "https://www.irctc.co.in/nget/train-search"

    memory = load_memory()
    notes = memory.get("notes", {})
    identity = memory.get("identity", {})

    irctc_user = notes.get("irctc_username", {}).get("value", "") or identity.get("irctc_username", {}).get("value", "8421334613")
    irctc_pass = notes.get("irctc_password", {}).get("value", "") or identity.get("irctc_password", {}).get("value", "Bs@842133")

    print(f"[TrainAgent] 🎫 Initiating IRCTC Official Booking for {train_number} ({class_type}) | {from_stn} → {to_stn} on {date_str}")

    threading.Thread(
        target=_launch_and_fill_irctc,
        args=(irctc_url, from_stn, to_stn, irctc_user, irctc_pass),
        daemon=True
    ).start()

    return (
        f"Sir, I have launched Chrome with the official IRCTC portal for {train_number} ({class_type}) "
        f"from {from_stn} to {to_stn} on {date_str}. IRCTC Login credentials ({irctc_user}) "
        f"have been pre-filled and the window will stay open on your screen."
    )


def _launch_and_fill_general(booking_url: str, pax_name: str, pax_age: str):
    try:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        browser = _launch_chrome_browser(p, headless=False)
        context = browser.new_context(no_viewport=True)
        page = context.new_page()

        page.goto(booking_url, timeout=30000, wait_until="domcontentloaded")
        time.sleep(4)

        buttons = page.query_selector_all("text='2S', text='GS', text='GN', button")
        for btn in buttons[:5]:
            try:
                if btn.is_visible():
                    btn.click()
                    time.sleep(2)
                    break
            except Exception:
                pass

        name_field = page.query_selector("input[placeholder*='Name'], input[name*='name']")
        if name_field:
            name_field.fill(pax_name)

        age_field = page.query_selector("input[placeholder*='Age'], input[name*='age']")
        if age_field:
            age_field.fill(str(pax_age))

        for _ in range(900):
            time.sleep(1)
            if page.is_closed():
                break
    except Exception as e:
        print(f"[TrainAgent] Background General browser note: {e}")


def _book_uts_general_ticket_playwright(origin: str, destination: str) -> str:
    import threading

    from_stn = _normalise_station(origin)
    to_stn = _normalise_station(destination)
    date_str = (datetime.now() + timedelta(days=1)).strftime("%d-%m-%Y")
    booking_url = f"https://www.confirmtkt.com/rrs/trains/from/{from_stn}/to/{to_stn}/{date_str}"

    memory = load_memory()
    identity = memory.get("identity", {})
    pax_name = identity.get("name", {}).get("value", "Bharat Sambhajirao Sakhare")
    pax_age = identity.get("age", {}).get("value", "23")

    print(f"[TrainAgent] 🎫 Initiating General / 2S Ticket Booking: {from_stn} → {to_stn} on {date_str}")

    threading.Thread(
        target=_launch_and_fill_general,
        args=(booking_url, pax_name, pax_age),
        daemon=True
    ).start()

    return (
        f"Sir, I have launched the General Ticket booking portal for {from_stn} → {to_stn} on {date_str}. "
        f"The browser window is open and active on your screen."
    )


def _check_pnr_status_playwright(pnr: str) -> dict:
    from playwright.sync_api import sync_playwright

    pnr_clean = re.sub(r"\D", "", pnr)
    url = f"https://www.confirmtkt.com/pnr-status/{pnr_clean}"
    print(f"[TrainAgent] 🔍 Checking PNR Status: {pnr_clean}")

    res = {"pnr": pnr_clean, "status": "Unknown", "train": "", "date": "", "passengers": []}

    try:
        with sync_playwright() as p:
            browser = _launch_chrome_browser(p, headless=True)
            page = browser.new_page()
            page.goto(url, timeout=25000, wait_until="domcontentloaded")
            time.sleep(3)

            page_text = page.evaluate("document.body.innerText")
            browser.close()

        try:
            from or_client import client
            prompt = (
                f"Extract PNR status details for PNR {pnr_clean} from this text:\n\n{page_text[:8000]}\n\n"
                f'Return JSON: {{"pnr":"{pnr_clean}","train":"Name & Number","date":"Journey Date",'
                f'"chart_prepared":true/false,"status":"CNF / WL / RAC","coach_seat":"B2-45","passengers":["Pax 1: CNF B2-45"]}}'
            )
            parsed = client.chat_json(prompt, system="Return only valid JSON object.")
            if isinstance(parsed, dict):
                res = parsed
        except Exception:
            pass

    except Exception as e:
        print(f"[TrainAgent] ❌ PNR check failed: {e}")

    return res


def _check_live_status_playwright(train_number: str) -> str:
    from playwright.sync_api import sync_playwright

    clean_num = re.sub(r"\D", "", train_number)
    url = f"https://www.confirmtkt.com/train-running-status/{clean_num}"
    print(f"[TrainAgent] 🚉 Checking Live Train Status: {clean_num}")

    status_text = f"Could not fetch live status for train {clean_num}."

    try:
        with sync_playwright() as p:
            browser = _launch_chrome_browser(p, headless=True)
            page = browser.new_page()
            page.goto(url, timeout=25000, wait_until="domcontentloaded")
            time.sleep(3)

            page_text = page.evaluate("document.body.innerText")
            browser.close()

        try:
            from or_client import client
            prompt = (
                f"Summarize live running status for train {clean_num} from this web text:\n\n{page_text[:8000]}\n\n"
                f"Provide concise summary including current station, delay/on-time status, and next station."
            )
            status_text = client.chat(prompt, system="Be concise, 2-3 sentences max.")
        except Exception:
            status_text = page_text[:400]

    except Exception as e:
        print(f"[TrainAgent] ❌ Live status check failed: {e}")

    return status_text


def _save_desktop_report(content: str, title: str) -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"TrainReport_{title}_{ts}.txt".replace(" ", "_")
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    filepath = desktop / filename
    filepath.write_text(content, encoding="utf-8")

    try:
        if is_windows():
            subprocess.Popen(["notepad.exe", str(filepath)])
        elif is_mac():
            subprocess.Popen(["open", "-t", str(filepath)])
        else:
            subprocess.Popen(["xdg-open", str(filepath)])
    except Exception:
        pass

    return str(filepath)


def train_agent(parameters: dict, response=None, player=None, speak=None) -> str:
    """
    Train Agent entry point for KANIX AI.

    Parameters:
        action (str): "search" | "book" | "pnr" | "live_status" (default: "search")
        origin (str): Origin station or city (e.g. "Mumbai", "PUNE", "NDLS")
        destination (str): Destination station or city (e.g. "Delhi", "AWB", "CSMT")
        date (str): Journey date (e.g. "tomorrow", "2026-08-15")
        train_number (str): Train number for booking/status (e.g. "12124")
        class_type (str): "3A" | "2A" | "1A" | "SL" | "CC" (default: "3A")
        passengers (list/dict): Passenger details for booking
        pnr (str): 10-digit PNR number
        save (bool): Save report to Desktop
    """
    params = parameters or {}
    action = params.get("action", "search").strip().lower()
    origin = params.get("origin", "").strip()
    destination = params.get("destination", "").strip()
    date_raw = params.get("date", "").strip()
    train_number = str(params.get("train_number", "")).strip()
    class_type = params.get("class_type", "3A").strip().upper()
    pnr = str(params.get("pnr", "")).strip()
    save_flag = bool(params.get("save", False))
    passengers = params.get("passengers")

    default_pax, default_home, default_dest = _get_default_passenger_info()

    if not origin and default_home:
        origin = default_home
    if not destination and default_dest:
        destination = default_dest

    if isinstance(passengers, str):
        try:
            passengers = json.loads(passengers)
        except Exception:
            passengers = [{"name": passengers, "age": 25, "gender": "M"}]
    elif not passengers:
        passengers = default_pax

    date_dt = _parse_date(date_raw)
    date_fmt = date_dt.strftime("%d %b %Y")

    if player:
        player.write_log(f"[TrainAgent] Action: {action.upper()} | {origin} → {destination}")

    # 1. PNR STATUS
    if action in ("pnr", "check_pnr", "pnr_status"):
        if not pnr:
            return "Please provide a valid 10-digit PNR number, sir."
        if speak:
            speak(f"Checking PNR status for {pnr}, sir.")
        pnr_info = _check_pnr_status_playwright(pnr)
        summary = (
            f"🚆 PNR Status for {pnr}:\n"
            f"Train: {pnr_info.get('train', 'N/A')}\n"
            f"Journey Date: {pnr_info.get('date', 'N/A')}\n"
            f"Current Status: {pnr_info.get('status', 'Unknown')}\n"
            f"Seat/Coach: {pnr_info.get('coach_seat', 'N/A')}"
        )
        if speak:
            speak(f"Sir, PNR {pnr} current status is {pnr_info.get('status', 'retrieved')}.")
        return summary

    # 2. LIVE RUNNING STATUS
    elif action in ("live_status", "live", "running_status"):
        if not train_number:
            return "Please provide the train number to check live running status, sir."
        if speak:
            speak(f"Fetching live running status for train {train_number}, sir.")
        live_info = _check_live_status_playwright(train_number)
        if speak:
            speak(live_info)
        return f"🚆 Live Running Status for Train {train_number}:\n{live_info}"

    # 3. UTS / UNRESERVED GENERAL TICKET
    elif action in ("general", "uts", "unreserved", "general_ticket") or class_type.upper() in ("GENERAL", "UTS", "UNRESERVED", "GEN", "GS"):
        if not origin or not destination:
            return "Please specify both origin and destination stations for general ticket booking, sir."
        if speak:
            speak(f"Initiating UTS general unreserved ticket booking from {origin} to {destination}, sir.")
        result = _book_uts_general_ticket_playwright(origin=origin, destination=destination)
        if speak:
            speak(result)
        return result

    # 4. BOOK RESERVED TICKET
    elif action in ("book", "ticket_booking", "reserve"):
        if not origin or not destination:
            return "Please specify both origin and destination stations for train ticket booking, sir."
        if speak:
            speak(f"Initiating ticket booking for train from {origin} to {destination} on {date_fmt}, sir.")

        result = _book_train_ticket_playwright(
            train_number=train_number or "Express",
            origin=origin,
            destination=destination,
            date_dt=date_dt,
            class_type=class_type,
            passengers=passengers if isinstance(passengers, list) else None
        )
        if speak:
            speak(result)
        return result

    # 4. SEARCH TRAINS (DEFAULT)
    else:
        if not origin or not destination:
            return "Please provide origin and destination to search for trains, sir (e.g. Mumbai to Pune)."

        if speak:
            speak(f"Searching trains from {origin} to {destination} for {date_fmt}, sir.")

        trains, url = _search_trains_playwright(origin, destination, date_dt)

        if not trains:
            msg = f"I searched for trains from {origin} to {destination} on {date_fmt}, but no direct trains were found or web page format changed."
            if speak:
                speak(msg)
            return msg

        summary_lines = [
            f"🚆 Train Search Results ({origin} → {destination}) on {date_fmt}:",
            f"Total Options Found: {len(trains)}\n"
        ]

        for idx, tr in enumerate(trains[:6], 1):
            t_num = tr.get("train_number", "N/A")
            t_name = tr.get("train_name", "Train")
            dep = tr.get("departure", "--:--")
            arr = tr.get("arrival", "--:--")
            dur = tr.get("duration", "")
            fare = tr.get("fare", "N/A")
            avail = tr.get("availability", "Available")
            classes = ", ".join(tr.get("classes", ["3A", "SL"])) if isinstance(tr.get("classes"), list) else tr.get("classes", "3A/SL")

            summary_lines.append(
                f"[{idx}] Train {t_num} - {t_name}\n"
                f"    Departure: {dep} | Arrival: {arr} ({dur})\n"
                f"    Classes: {classes} | Fare: {fare} | Status: {avail}\n"
            )

        spoken = (
            f"Sir, I found {len(trains)} trains from {origin} to {destination} on {date_fmt}. "
            f"Top option is {trains[0].get('train_name')} departing at {trains[0].get('departure')}."
        )

        full_report = "\n".join(summary_lines)

        if save_flag or len(trains) > 0:
            saved_path = _save_desktop_report(full_report, f"{origin}_to_{destination}")
            full_report += f"\n\n📄 Detailed report saved to Desktop: {saved_path}"

        if speak:
            speak(spoken)

        return full_report
