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
    "mumbai": "CSMT", "mumbai csmt": "CSMT", "csmt": "CSMT", "cst": "CSMT",
    "mumbai central": "MMCT", "mmct": "MMCT", "bandra": "BDTS", "bdts": "BDTS",
    "dadar": "DR", "dr": "DR", "thane": "TNA", "tna": "TNA", "kalyan": "KYN", "kyn": "KYN",
    "delhi": "NDLS", "new delhi": "NDLS", "ndls": "NDLS", "old delhi": "DLI", "dli": "DLI",
    "nizamuddin": "NZM", "hazrat nizamuddin": "NZM", "nzm": "NZM", "anand vihar": "ANVT", "anvt": "ANVT",
    "pune": "PUNE", "pune jn": "PUNE", "shivajinagar": "SVJR",
    "aurangabad": "AWB", "chhatrapati sambhajinagar": "AWB", "sambhajinagar": "AWB", "awb": "AWB",
    "jalna": "J", "j": "J", "partur": "PTU", "ptu": "PTU", "selu": "SELU", "rotegaon": "RGO",
    "manmad": "MMR", "mmr": "MMR", "nagarsol": "NSL", "nsl": "NSL",
    "dharmabad": "DAB", "dab": "DAB", "dharmbad": "DAB", "darmabad": "DAB",
    "nanded": "NED", "hazur sahib nanded": "NED", "hadr sahib nanded": "NED", "ned": "NED",
    "mudkhed": "MUE", "mue": "MUE", "mudkhed jn": "MUE",
    "nizamabad": "NZB", "nzb": "NZB", "parbhani": "PBN", "pbn": "PBN",
    "kacheguda": "KCG", "kcg": "KCG", "secunderabad": "SC", "sc": "SC", "hyderabad": "HYB", "hyb": "HYB",
    "lingampalli": "LPI", "lpi": "LPI",
    "ahmedabad": "ADI", "adi": "ADI", "surat": "ST", "st": "ST", "vadodara": "BRC", "brc": "BRC",
    "nagpur": "NGP", "ngp": "NGP", "nashik": "NK", "nashik road": "NK", "nk": "NK",
    "kolkata": "HWH", "howrah": "HWH", "hwh": "HWH", "sealdah": "SDAH", "sdah": "SDAH", "shalimar": "SHM",
    "chennai": "MAS", "chennai central": "MAS", "mas": "MAS", "chennai egmore": "MS",
    "bengaluru": "SBC", "bangalore": "SBC", "sbc": "SBC", "yesvantpur": "YPR", "ypr": "YPR",
    "goa": "MAO", "madgaon": "MAO", "mao": "MAO", "vasco da gama": "VSG",
    "jaipur": "JP", "jp": "JP", "jodhpur": "JU", "udaipur": "UDZ",
    "lucknow": "LKO", "lko": "LKO", "lucknow charbagh": "LKO", "kanpur": "CNB", "cnb": "CNB",
    "patna": "PNBE", "pnbe": "PNBE", "varanasi": "BSB", "bsb": "BSB", "indore": "INDB", "indb": "INDB",
    "bhopal": "BPL", "bpl": "BPL", "rani kamlapati": "RKMP", "rkmp": "RKMP",
    "latur": "LUR", "lur": "LUR", "solapur": "SUR", "sur": "SUR", "kolhapur": "KOP", "kop": "KOP",
    "akola": "AK", "ak": "AK", "amravati": "AMI", "ami": "AMI", "chandrapur": "CD", "cd": "CD",
    "tirupati": "TPTY", "tpty": "TPTY", "vijayawada": "BZA", "bza": "BZA", "visakhapatnam": "VSKP", "vskp": "VSKP",
}


def _normalise_station(raw: str) -> str:
    if not raw:
        return ""
    # Check for code inside parentheses e.g. "Dharmabad (DAB)" -> "DAB"
    code_match = re.search(r"\(([A-Z]{3,4})\)", raw)
    if code_match:
        return code_match.group(1).upper()
    
    cleaned = raw.strip().lower()
    if cleaned in _STATION_CODES:
        return _STATION_CODES[cleaned]

    for key, val in _STATION_CODES.items():
        if len(key) > 3 and key in cleaned:
            return val

    raw_upper = raw.strip().upper()
    if re.match(r"^[A-Z]{3,4}$", raw_upper):
        return raw_upper

    return _STATION_CODES.get(cleaned, raw_upper)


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
    """Launches Google Chrome browser (or fallback Chromium) with anti-detection flags."""
    args = [
        "--start-maximized",
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-setuid-sandbox"
    ]
    try:
        return p.chromium.launch(channel="chrome", headless=headless, args=args)
    except Exception:
        return p.chromium.launch(headless=headless, args=args)


def _search_trains_playwright(origin: str, destination: str, date_dt: datetime) -> tuple[list[dict], str]:
    from playwright.sync_api import sync_playwright

    from_stn = _normalise_station(origin)
    to_stn = _normalise_station(destination)
    date_str_ddmmyyyy = date_dt.strftime("%d-%m-%Y")
    date_fmt_irctc = date_dt.strftime("%d/%m/%Y")

    url = "https://www.irctc.co.in/nget/train-search"
    trains = []

    print(f"[TrainAgent] 🌐 Searching trains on Official IRCTC: {from_stn} → {to_stn} on {date_str_ddmmyyyy}")

    try:
        with sync_playwright() as p:
            browser = _launch_chrome_browser(p, headless=False)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                no_viewport=True
            )
            page = context.new_page()

            page_text = ""
            try:
                page.goto(url, timeout=45000, wait_until="domcontentloaded")
                time.sleep(3)

                # Dismiss IRCTC popups
                try:
                    page.keyboard.press("Escape")
                    time.sleep(0.3)
                    btns = page.query_selector_all("button.btn-primary, button:has-text('OK'), button:has-text('AGREE')")
                    for b in btns:
                        if b and b.is_visible():
                            b.click()
                            time.sleep(0.3)
                except Exception:
                    pass

                # Fill origin station
                inp_origin = page.query_selector("p-autocomplete[formcontrolname='origin'] input, p-autocomplete#origin input, input[placeholder*='From']")
                if inp_origin and inp_origin.is_visible():
                    try:
                        inp_origin.focus()
                        inp_origin.click(force=True)
                    except Exception:
                        pass
                    time.sleep(0.3)
                    inp_origin.fill("")
                    inp_origin.type(from_stn, delay=80)
                    time.sleep(1.2)
                    drop_items = page.query_selector_all("ul.ui-autocomplete-items li, p-autocompletepanel li, span.p-autocomplete-panel li, li.p-autocomplete-item")
                    for item in drop_items:
                        if item and item.is_visible() and from_stn.upper() in item.inner_text().upper():
                            try:
                                item.click(force=True)
                            except Exception:
                                pass
                            time.sleep(0.4)
                            break

                # Fill destination station
                inp_dest = page.query_selector("p-autocomplete[formcontrolname='destination'] input, p-autocomplete#destination input, input[placeholder*='To']")
                if inp_dest and inp_dest.is_visible():
                    try:
                        inp_dest.focus()
                        inp_dest.click(force=True)
                    except Exception:
                        pass
                    time.sleep(0.3)
                    inp_dest.fill("")
                    inp_dest.type(to_stn, delay=80)
                    time.sleep(1.2)
                    drop_items = page.query_selector_all("ul.ui-autocomplete-items li, p-autocompletepanel li, span.p-autocomplete-panel li, li.p-autocomplete-item")
                    for item in drop_items:
                        if item and item.is_visible() and to_stn.upper() in item.inner_text().upper():
                            try:
                                item.click(force=True)
                            except Exception:
                                pass
                            time.sleep(0.4)
                            break

                # Fill date
                cal_inp = page.query_selector("p-calendar[formcontrolname='journeyDate'] input, p-calendar input")
                if cal_inp and cal_inp.is_visible():
                    try:
                        cal_inp.focus()
                        cal_inp.click(force=True)
                    except Exception:
                        pass
                    time.sleep(0.3)
                    cal_inp.fill("")
                    cal_inp.type(date_fmt_irctc, delay=60)
                    time.sleep(0.4)
                    page.keyboard.press("Tab")

                # Click Search button
                s_btn = page.query_selector("button.search_btn, button[type='submit'], button:has-text('Search')")
                if s_btn and s_btn.is_visible():
                    try:
                        s_btn.click(force=True)
                    except Exception:
                        pass
                    time.sleep(5)

                page_text = page.evaluate("document.body.innerText") or ""

            except Exception as nav_err:
                print(f"[TrainAgent] IRCTC search navigation note: {nav_err}")

            browser.close()

        try:
            from or_client import client
            prompt = (
                f"Extract train options from {origin} ({from_stn}) to {destination} ({to_stn}) "
                f"on {date_str_ddmmyyyy} from this IRCTC web page text:\n\n{page_text[:12000]}\n\n"
                f"Return a JSON array of up to 6 train objects:\n"
                f'[{{"train_number":"12124","train_name":"Deccan Queen","departure":"07:15","arrival":"10:25",'
                f'"duration":"03h 10m","classes":["CC","2S"],"fare":"₹350","availability":"AVAILABLE"}}]\n'
                f"If no trains are listed, return: []"
            )
            parsed = client.chat_json(prompt, system="Return only valid JSON array. No markdown, no extra commentary.")
            if isinstance(parsed, list):
                trains = parsed
        except Exception as e:
            print(f"[TrainAgent] ⚠️ LLM parsing error: {e}")

    except Exception as e:
        print(f"[TrainAgent] ❌ IRCTC Browser search failed: {e}")

    return trains, url


def _launch_and_fill_irctc(
    irctc_url: str,
    from_stn: str,
    to_stn: str,
    irctc_user: str,
    irctc_pass: str,
    date_dt: datetime,
    train_number: str = "",
    class_type: str = "3A",
    quota: str = "GN",
    passengers: list[dict] = None
):
    try:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        browser = _launch_chrome_browser(p, headless=False)
        context = browser.new_context(no_viewport=True)

        # Official IRCTC Portal
        page = context.new_page()
        page.goto(irctc_url, timeout=45000, wait_until="domcontentloaded")
        time.sleep(3)

        # Helper to dismiss popups / disclaimers
        def dismiss_popups():
            try:
                page.keyboard.press("Escape")
                time.sleep(0.3)
                btns = page.query_selector_all(
                    "button.btn-primary, button.ui-button, button:has-text('OK'), "
                    "button:has-text('AGREE'), button:has-text('DISMISS'), button:has-text('ACCEPT')"
                )
                for b in btns:
                    if b and b.is_visible():
                        b.click()
                        time.sleep(0.3)
            except Exception:
                pass

        dismiss_popups()

        # Helper for IRCTC Autocomplete inputs (Origin & Destination)
        def fill_irctc_autocomplete(field_type: str, station_code: str):
            try:
                selectors = [
                    f"p-autocomplete[formcontrolname='{field_type}'] input",
                    f"p-autocomplete#{field_type} input",
                    f"input[placeholder*='{'From' if field_type == 'origin' else 'To'}']",
                    f"input[placeholder*='{field_type.capitalize()}']",
                    f"p-autocomplete:nth-of-type({'1' if field_type == 'origin' else '2'}) input",
                    "input.ui-inputtext"
                ]
                input_el = None
                for sel in selectors:
                    el = page.query_selector(sel)
                    if el and el.is_visible():
                        input_el = el
                        break

                if not input_el:
                    inputs = page.query_selector_all("p-autocomplete input")
                    idx = 0 if field_type == "origin" else 1
                    if len(inputs) > idx:
                        input_el = inputs[idx]

                if input_el:
                    try:
                        input_el.focus()
                        input_el.click(force=True)
                    except Exception:
                        pass
                    time.sleep(0.3)
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    input_el.fill("")
                    time.sleep(0.3)

                    for ch in station_code:
                        input_el.type(ch, delay=80)

                    time.sleep(1.5)

                    dropdown_items = page.query_selector_all(
                        "ul.ui-autocomplete-items li, p-autocompletepanel li, span.p-autocomplete-panel li, "
                        "ul[role='listbox'] li, li.p-autocomplete-item, li.ui-autocomplete-list-item"
                    )
                    clicked = False
                    for item in dropdown_items:
                        try:
                            if item and item.is_visible():
                                txt = item.inner_text()
                                if station_code.upper() in txt.upper():
                                    item.click(force=True)
                                    clicked = True
                                    time.sleep(0.5)
                                    break
                        except Exception:
                            pass

                    if not clicked and dropdown_items:
                        try:
                            if dropdown_items[0].is_visible():
                                dropdown_items[0].click(force=True)
                                clicked = True
                                time.sleep(0.5)
                        except Exception:
                            pass

                    if not clicked:
                        page.keyboard.press("ArrowDown")
                        time.sleep(0.3)
                        page.keyboard.press("Enter")
                        time.sleep(0.5)

            except Exception as ex:
                print(f"[TrainAgent] Station fill error ({field_type}): {ex}")

        # Auto-fill Origin and Destination
        fill_irctc_autocomplete("origin", from_stn)
        fill_irctc_autocomplete("destination", to_stn)

        # Auto-fill Date (Format: DD/MM/YYYY)
        try:
            date_fmt_irctc = date_dt.strftime("%d/%m/%Y")
            cal_input = page.query_selector("p-calendar[formcontrolname='journeyDate'] input, p-calendar input, input[placeholder*='Date']")
            if cal_input and cal_input.is_visible():
                cal_input.click()
                time.sleep(0.3)
                page.keyboard.press("Control+A")
                page.keyboard.press("Backspace")
                cal_input.fill("")
                cal_input.type(date_fmt_irctc, delay=60)
                time.sleep(0.5)
                page.keyboard.press("Tab")
                time.sleep(0.5)
        except Exception as date_err:
            print(f"[TrainAgent] Date fill note: {date_err}")

        # Select Class dropdown if specified
        try:
            if class_type and class_type.upper() not in ("ALL", "3A"):
                class_dd = page.query_selector("p-dropdown[formcontrolname='journeyClass'], p-dropdown#journeyClass")
                if class_dd and class_dd.is_visible():
                    class_dd.click()
                    time.sleep(0.8)
                    opt = page.query_selector(f"li:has-text('{class_type}'), p-dropdownitem:has-text('{class_type}')")
                    if opt and opt.is_visible():
                        opt.click()
                        time.sleep(0.5)
        except Exception as class_err:
            print(f"[TrainAgent] Class select note: {class_err}")

        # Select Quota dropdown if specified
        try:
            if quota and quota.upper() not in ("GENERAL", "GN"):
                quota_dd = page.query_selector("p-dropdown[formcontrolname='journeyQuota'], p-dropdown#journeyQuota")
                if quota_dd and quota_dd.is_visible():
                    quota_dd.click()
                    time.sleep(0.8)
                    q_text = "TATKAL" if quota.upper() in ("TQ", "TATKAL") else quota.upper()
                    opt = page.query_selector(f"li:has-text('{q_text}'), p-dropdownitem:has-text('{q_text}')")
                    if opt and opt.is_visible():
                        opt.click()
                        time.sleep(0.5)
        except Exception as quota_err:
            print(f"[TrainAgent] Quota select note: {quota_err}")

        # Helper to pre-fill login modal
        def try_prefill_login():
            try:
                user_selectors = [
                    "input[formcontrolname='userId']",
                    "input[formcontrolname='userid']",
                    "input[placeholder*='User']",
                    "input[placeholder*='उपयोगकर्ता']",
                    "input#userId",
                    "input[name='userId']",
                    "app-login input[type='text']",
                    ".login-modal input[type='text']",
                    "p-dialog input[type='text']"
                ]
                u_field = None
                for sel in user_selectors:
                    el = page.query_selector(sel)
                    if el and el.is_visible():
                        u_field = el
                        break

                if u_field and irctc_user:
                    u_field.focus()
                    try:
                        u_field.click(force=True)
                    except Exception:
                        pass
                    u_field.fill("")
                    u_field.type(irctc_user, delay=50)

                pass_selectors = [
                    "input[formcontrolname='password']",
                    "input[placeholder*='Password']",
                    "input[placeholder*='पासवर्ड']",
                    "input#pwd",
                    "input[name='password']",
                    "input[type='password']"
                ]
                p_field = None
                for sel in pass_selectors:
                    el = page.query_selector(sel)
                    if el and el.is_visible():
                        p_field = el
                        break

                if p_field and irctc_pass:
                    p_field.focus()
                    try:
                        p_field.click(force=True)
                    except Exception:
                        pass
                    p_field.fill("")
                    p_field.type(irctc_pass, delay=50)

                # AI Vision CAPTCHA solving & auto-fill
                captcha_field_sel = "input[formcontrolname='captcha'], input#captcha, input[placeholder*='Captcha'], input[placeholder*='कैप्चा']"
                captcha_img_sel = "img#captchaImg, img.captcha-img, img[src*='captcha'], app-captcha img, div.captcha-img img, img.captcha"

                captcha_field = page.query_selector(captcha_field_sel)
                captcha_img = page.query_selector(captcha_img_sel)

                if captcha_field and captcha_field.is_visible():
                    captcha_field.focus()
                    try:
                        captcha_field.click(force=True)
                    except Exception:
                        pass

                    if captcha_img and captcha_img.is_visible():
                        try:
                            from actions.captcha_solver import auto_fill_captcha
                            auto_fill_captcha(page, captcha_img_sel, captcha_field_sel)
                        except Exception as c_err:
                            print(f"[TrainAgent] Vision CAPTCHA solve note: {c_err}")

            except Exception as ex:
                print(f"[TrainAgent] Login pre-fill error: {ex}")

        # Pre-fill IRCTC Login Modal on header if button present
        try:
            login_link = page.query_selector("a.loginText, a[aria-label='Click here to Login'], button:has-text('LOGIN'), a:has-text('LOGIN')")
            if login_link and login_link.is_visible():
                login_link.click()
                time.sleep(1.5)
                try_prefill_login()
        except Exception as login_err:
            print(f"[TrainAgent] Header login pre-fill note: {login_err}")

        # Click Search button
        try:
            search_btn = page.query_selector("button.search_btn, button[type='submit'], button:has-text('Search')")
            if search_btn and search_btn.is_visible():
                search_btn.click()
                time.sleep(4)
        except Exception:
            pass

        # Train selection & booking click if search results load
        try:
            page.wait_for_selector("app-train-avl-enq, div.train-heading, div.ticket-booking", timeout=10000)
            train_cards = page.query_selector_all("app-train-avl-enq, div.train-heading, div.ticket-booking")

            target_card = None
            if train_number and len(train_number) >= 4:
                for card in train_cards:
                    txt = card.inner_text()
                    if train_number in txt:
                        target_card = card
                        break

            if not target_card and train_cards:
                target_card = train_cards[0]

            if target_card:
                target_card.scroll_into_view_if_needed()
                time.sleep(0.5)

                # Look for class button (SL, Sleeper, 3A, 2A, 1A, etc.)
                class_btn = target_card.query_selector(
                    f"div:has-text('{class_type}'), td:has-text('{class_type}'), span:has-text('{class_type}')"
                )
                if not class_btn and class_type.upper() == "SL":
                    class_btn = target_card.query_selector("div:has-text('Sleeper'), td:has-text('Sleeper'), span:has-text('Sleeper')")

                if class_btn and class_btn.is_visible():
                    try:
                        class_btn.click(force=True)
                    except Exception:
                        class_btn.click()
                    time.sleep(2)

                    # Retry finding Book Now button as availability loads
                    book_btn = None
                    for _ in range(5):
                        book_btn = target_card.query_selector("button:has-text('Book Now'), button:has-text('BOOK NOW'), button.btn-primary")
                        if not book_btn:
                            book_btn = page.query_selector("button:has-text('Book Now'), button:has-text('BOOK NOW')")
                        if book_btn and book_btn.is_visible():
                            break
                        time.sleep(1)

                    if book_btn and book_btn.is_visible():
                        try:
                            book_btn.click(force=True)
                        except Exception:
                            book_btn.click()
                        time.sleep(2)

                        # Handle confirmation dialogs ("Do you want to proceed?", "Senior Citizen", etc.)
                        for _ in range(3):
                            confirm_btn = page.query_selector("button:has-text('Yes'), button:has-text('AGREE'), button:has-text('OK'), button:has-text('PROCEED')")
                            if confirm_btn and confirm_btn.is_visible():
                                try:
                                    confirm_btn.click(force=True)
                                except Exception:
                                    confirm_btn.click()
                                time.sleep(1)

                        # Handle login modal if required after Book Now click
                        for _ in range(60):
                            login_modal = page.query_selector("app-login, div.login-modal, p-dialog:has-text('SIGN IN'), p-dialog:has-text('लॉगिन')")
                            if login_modal and login_modal.is_visible():
                                try_prefill_login()
                                time.sleep(2)
                            else:
                                break

        except Exception as train_sel_err:
            print(f"[TrainAgent] Train selection note: {train_sel_err}")

        # Auto-fill passenger details if passenger input form is present
        try:
            for _ in range(30):
                pax_inputs = page.query_selector_all("input[placeholder*='Passenger Name'], p-autocomplete[formcontrolname='passengerName'] input, input[formcontrolname='passengerName']")
                if pax_inputs and pax_inputs[0].is_visible():
                    break
                time.sleep(1)

            if passengers:
                pax_inputs = page.query_selector_all("input[placeholder*='Passenger Name'], p-autocomplete[formcontrolname='passengerName'] input, input[formcontrolname='passengerName']")
                for idx, pax in enumerate(passengers):
                    if idx < len(pax_inputs):
                        pax_inputs[idx].focus()
                        pax_inputs[idx].fill(pax.get("name", ""))
                        age_inputs = page.query_selector_all("input[placeholder*='Age'], input[formcontrolname='passengerAge']")
                        if idx < len(age_inputs):
                            age_inputs[idx].focus()
                            age_inputs[idx].fill(str(pax.get("age", "")))
                        gender_selects = page.query_selector_all("select[formcontrolname='passengerGender'], p-dropdown[formcontrolname='passengerGender']")
                        if idx < len(gender_selects):
                            try:
                                g_text = "Male" if pax.get("gender", "M").upper().startswith("M") else "Female"
                                gender_selects[idx].click()
                                time.sleep(0.3)
                                g_opt = page.query_selector(f"option:has-text('{g_text}'), li:has-text('{g_text}')")
                                if g_opt and g_opt.is_visible():
                                    g_opt.click()
                            except Exception:
                                pass

                phone_input = page.query_selector("input[formcontrolname='mobileNumber'], input[placeholder*='Mobile']")
                if phone_input and passengers[0].get("phone"):
                    phone_input.focus()
                    phone_input.fill(passengers[0].get("phone"))
        except Exception as pax_err:
            print(f"[TrainAgent] Passenger fill note: {pax_err}")

        try:
            page.bring_to_front()
        except Exception:
            pass

        # Keep browser open for user interaction (captcha / payment)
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
    quota: str = "GN",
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

    irctc_user = notes.get("irctc_username", {}).get("value", "") or identity.get("irctc_username", {}).get("value", "Sakharebhushan4648")
    irctc_pass = notes.get("irctc_password", {}).get("value", "") or identity.get("irctc_password", {}).get("value", "Sakhare468")

    print(f"[TrainAgent] 🎫 Initiating IRCTC Official Booking for {train_number} ({class_type}/{quota}) | {from_stn} → {to_stn} on {date_str}")

    t = threading.Thread(
        target=_launch_and_fill_irctc,
        args=(irctc_url, from_stn, to_stn, irctc_user, irctc_pass, date_dt, train_number, class_type, quota, passengers),
        daemon=False
    )
    t.start()

    return (
        f"Sir, I have launched Google Chrome with official IRCTC portal for {train_number} ({class_type}) "
        f"from {from_stn} to {to_stn} on {date_str}. IRCTC Login credentials ({irctc_user}) "
        f"have been pre-filled. Please complete CAPTCHA and payment on screen."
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
    booking_url = "https://www.irctc.co.in/nget/train-search"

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
    url = f"https://www.irctc.co.in/nget/enquiry/pnr-enquiry"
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
            page.goto(url, timeout=30000, wait_until="domcontentloaded")
            time.sleep(3)

            page_text = page.evaluate("document.body.innerText") or ""

            # If current date tab shows "Yet to start", check if Yesterday's run is currently active on track
            if "yet to start" in page_text.lower() or "not started" in page_text.lower() or "scheduled" in page_text.lower():
                try:
                    selects = page.query_selector_all("select")
                    for sel in selects:
                        opts = sel.query_selector_all("option")
                        yest_val = None
                        for o in opts:
                            txt = o.inner_text().strip()
                            if "yesterday" in txt.lower():
                                yest_val = o.get_attribute("value")
                                break
                        if yest_val:
                            sel.select_option(value=yest_val)
                            time.sleep(0.5)
                            s_btn = page.query_selector("button:has-text('Submit'), input[type='submit']")
                            if s_btn and s_btn.is_visible():
                                s_btn.click()
                            time.sleep(3.5)
                            updated_text = page.evaluate("document.body.innerText") or ""
                            if "departed" in updated_text.lower() or "arrived" in updated_text.lower() or "running" in updated_text.lower():
                                page_text = updated_text
                            break
                except Exception as d_err:
                    print(f"[TrainAgent] Date switch note: {d_err}")

            browser.close()

        try:
            from or_client import client
            prompt = (
                f"Summarize live running status for train {clean_num} from this web page text:\n\n{page_text[:10000]}\n\n"
                f"Provide a clear, concise summary in Hinglish including:\n"
                f"1. Current location / station train has departed from or arrived at.\n"
                f"2. Delay / on-time status.\n"
                f"3. Next upcoming station."
            )
            status_text = client.chat(prompt, system="Be concise, 3-4 bullet points max.")
        except Exception:
            status_text = page_text[:500]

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
        origin (str): Origin station or city (e.g. "Mumbai", "PUNE", "NDLS", "DAB")
        destination (str): Destination station or city (e.g. "Delhi", "AWB", "CSMT", "MUE")
        date (str): Journey date (e.g. "tomorrow", "2026-08-15")
        train_number (str): Train number for booking/status (e.g. "12124")
        class_type (str): "3A" | "2A" | "1A" | "SL" | "CC" (default: "3A")
        quota (str): "GN" | "TQ" (Tatkal) | "LD" (Ladies) (default: "GN")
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
    quota = params.get("quota", "GN").strip().upper()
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
            quota=quota,
            passengers=passengers if isinstance(passengers, list) else None
        )
        if speak:
            speak(result)
        return result

    # 5. SEARCH TRAINS (DEFAULT)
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


if __name__ == "__main__":
    print("--- RUNNING TRAIN AGENT TEST ---")
    res = train_agent({
        "action": "search",
        "origin": "Dharmabad",
        "destination": "Aurangabad",
        "date": "tomorrow"
    })
    print(res)

