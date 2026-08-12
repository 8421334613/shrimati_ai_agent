import json
import sys
import time
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from memory.memory_manager import load_memory
from or_client import client

def _launch_chrome_browser(p, headless=False):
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


def _search_hotels_playwright(destination: str, checkin_dt: datetime, checkout_dt: datetime, guests: int = 2) -> tuple[list[dict], str]:
    from playwright.sync_api import sync_playwright

    checkin_str = checkin_dt.strftime("%Y-%m-%d")
    checkout_str = checkout_dt.strftime("%Y-%m-%d")
    dest_encoded = urllib.parse.quote(destination)

    search_url = (
        f"https://www.booking.com/searchresults.html?ss={dest_encoded}"
        f"&checkin={checkin_str}&checkout={checkout_str}&group_adults={guests}&order=price"
    )

    hotels = []
    print(f"[HotelFinder] Searching top-rated & budget hotels in {destination} ({checkin_str} to {checkout_str})...")

    try:
        with sync_playwright() as p:
            browser = _launch_chrome_browser(p, headless=False)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                no_viewport=True
            )
            page = context.new_page()

            page.goto(search_url, timeout=45000, wait_until="domcontentloaded")
            time.sleep(4)

            # Dismiss popups / cookies
            try:
                page.keyboard.press("Escape")
                dismiss_btn = page.query_selector("button[aria-label='Dismiss sign-in info.'], button#onetrust-accept-btn-handler")
                if dismiss_btn and dismiss_btn.is_visible():
                    dismiss_btn.click(force=True)
            except Exception:
                pass

            time.sleep(2)
            page_text = page.evaluate("document.body.innerText") or ""

            prompt = (
                f"Extract top 5 cheapest and best-rated hotel options in {destination} from this web text.\n"
                f"Text:\n{page_text[:7000]}\n\n"
                f"Return JSON array of objects with keys:\n"
                f"- name (string)\n"
                f"- price (string, e.g. ₹2,500/night)\n"
                f"- rating (string, e.g. 8.5/10 Very Good)\n"
                f"- location (string)\n"
                f"If no hotels found, return empty array []."
            )

            try:
                parsed = client.chat_json(prompt, system="Return only valid JSON array. No extra commentary.")
                if isinstance(parsed, list):
                    hotels = parsed
            except Exception as e:
                print(f"[HotelFinder] LLM JSON parse note: {e}")

    except Exception as e:
        print(f"[HotelFinder] ⚠️ Hotel search error: {e}")

    return hotels, search_url


def _launch_and_fill_hotel_booking(booking_url: str, pax_name: str, email: str, phone: str):
    import threading

    def _worker():
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = _launch_chrome_browser(p, headless=False)
                context = browser.new_context(no_viewport=True)
                page = context.new_page()

                page.goto(booking_url, timeout=45000, wait_until="domcontentloaded")
                time.sleep(4)

                # Pre-fill guest details if form fields are visible
                name_inputs = page.query_selector_all("input[name*='firstname'], input[placeholder*='First name'], input[placeholder*='Full Name'], input[name*='name']")
                if name_inputs:
                    try:
                        name_inputs[0].fill(pax_name)
                    except Exception:
                        pass

                email_inputs = page.query_selector_all("input[type='email'], input[name*='email'], input[placeholder*='Email']")
                if email_inputs and email:
                    try:
                        email_inputs[0].fill(email)
                    except Exception:
                        pass

                phone_inputs = page.query_selector_all("input[type='tel'], input[name*='phone'], input[placeholder*='Mobile']")
                if phone_inputs and phone:
                    try:
                        phone_inputs[0].fill(phone)
                    except Exception:
                        pass

                try:
                    page.bring_to_front()
                except Exception:
                    pass

                for _ in range(900):
                    time.sleep(1)
                    if page.is_closed():
                        break
        except Exception as e:
            print(f"[HotelFinder] Hotel booking browser note: {e}")

    t = threading.Thread(target=_worker, daemon=False)
    t.start()


def hotel_finder(data: dict) -> str:
    """Main entry point for Hotel & Stay Booking agent."""
    action = data.get("action", "search").lower()
    destination = data.get("destination", "").strip() or data.get("city", "").strip() or "Goa"

    checkin_str = data.get("checkin", "") or data.get("date", "")
    today = datetime.now()
    if not checkin_str or "tomorrow" in checkin_str.lower() or "kal" in checkin_str.lower():
        checkin_dt = today + timedelta(days=1)
    else:
        try:
            checkin_dt = datetime.strptime(checkin_str, "%Y-%m-%d")
        except Exception:
            checkin_dt = today + timedelta(days=1)

    checkout_dt = checkin_dt + timedelta(days=2)
    guests = int(data.get("guests", 2))

    memory = load_memory()
    identity = memory.get("identity", {})
    pax_name = identity.get("name", {}).get("value", "Bharat Sambhajirao Sakhare")
    email = identity.get("email", {}).get("value", "sakharerohit9373@gmail.com")
    phone = identity.get("phone", {}).get("value", "8421334613")

    if action == "book":
        hotel_name = data.get("hotel_name", destination)
        dest_encoded = urllib.parse.quote(hotel_name)
        booking_url = f"https://www.booking.com/searchresults.html?ss={dest_encoded}&checkin={checkin_dt.strftime('%Y-%m-%d')}&checkout={checkout_dt.strftime('%Y-%m-%d')}&group_adults={guests}"
        _launch_and_fill_hotel_booking(booking_url, pax_name, email, phone)
        return (
            f"Sir, I have launched Google Chrome for hotel booking of '{hotel_name}' in {destination}. "
            f"Guest details ({pax_name}, {email}, {phone}) have been pre-filled. Please complete room selection and payment on screen."
        )

    # Search action
    hotels, search_url = _search_hotels_playwright(destination, checkin_dt, checkout_dt, guests)
    if not hotels:
        _launch_and_fill_hotel_booking(search_url, pax_name, email, phone)
        return (
            f"Sir, I have launched Google Chrome with top hotel deals for {destination} "
            f"from {checkin_dt.strftime('%d %b %Y')} to {checkout_dt.strftime('%d %b %Y')} ({guests} guests). "
            f"Your guest details ({pax_name}) are ready for pre-fill."
        )

    out = [f"Top Budget & Best-Rated Hotels in {destination} ({checkin_dt.strftime('%d %b')} - {checkout_dt.strftime('%d %b %Y')}):"]
    for idx, h in enumerate(hotels[:5], 1):
        name = h.get("name", "Hotel")
        price = h.get("price", "N/A")
        rating = h.get("rating", "")
        loc = h.get("location", "")
        out.append(f"{idx}. **{name}** — {price} | Rating: {rating} {f'({loc})' if loc else ''}")

    out.append(f"\n💡 *Chrome browser window has been launched on screen for room selection and instant booking.*")
    return "\n".join(out)


if __name__ == "__main__":
    print("--- HotelFinder Self-Test ---")
    res = hotel_finder({"action": "search", "destination": "Pune", "guests": 2})
    print(res)
