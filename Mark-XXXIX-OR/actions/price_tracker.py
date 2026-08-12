import json
import os
import re
import sys
import time
import threading
import urllib.request
import urllib.parse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from or_client import client
from actions.telegram_bot import send_telegram_message

WATCHES_FILE = BASE_DIR / "config" / "price_watches.json"
_TRACKER_ACTIVE = False

def _load_watches() -> list[dict]:
    if WATCHES_FILE.exists():
        try:
            with open(WATCHES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_watches(watches: list[dict]):
    WATCHES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(WATCHES_FILE, "w", encoding="utf-8") as f:
        json.dump(watches, f, indent=4)


def add_price_watch(item_name_or_url: str, target_price: float, chat_id: str = None) -> str:
    """Adds a product or URL to the background price tracking list."""
    watches = _load_watches()
    watch_entry = {
        "id": int(time.time()),
        "query": item_name_or_url,
        "target_price": target_price,
        "chat_id": chat_id,
        "added_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    watches.append(watch_entry)
    _save_watches(watches)

    msg = f"[Price Tracker Added]:\nItem: {item_name_or_url}\nTarget Price: RS {target_price:,.2f}"
    if chat_id:
        send_telegram_message(msg, chat_id=chat_id)
    return msg


def fetch_current_price(query_or_url: str) -> float:
    """Fetches current price for a product query or e-commerce URL."""
    url = query_or_url
    if not (url.startswith("http://") or url.startswith("https://")):
        dest_encoded = urllib.parse.quote(query_or_url)
        url = f"https://www.amazon.in/s?k={dest_encoded}"

    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
            }
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
            # Extract price matching ₹ or RS
            matches = re.findall(r'(?:₹|Rs\.?)\s*([\d,]+)', html)
            if matches:
                prices = []
                for m in matches[:10]:
                    clean_p = float(m.replace(",", ""))
                    if 100 <= clean_p <= 500000:
                        prices.append(clean_p)
                if prices:
                    return min(prices)
    except Exception as e:
        print(f"[PriceTracker] Price fetch note: {e}")

    return 0.0


def check_all_price_watches() -> list[str]:
    """Checks all active price watches and alerts phone if target price drops."""
    watches = _load_watches()
    triggered = []

    for w in watches:
        query = w.get("query", "")
        target = float(w.get("target_price", 0))
        chat_id = w.get("chat_id")

        if query and target > 0:
            curr_price = fetch_current_price(query)
            if curr_price > 0 and curr_price <= target:
                alert_msg = (
                    f"🔥 *PRICE DROP ALERT! DEAL FOUND!*\n"
                    f"📦 *Product*: {query}\n"
                    f"💵 *Current Price*: ₹{curr_price:,.2f}\n"
                    f"🎯 *Target Price*: ₹{target:,.2f}\n"
                    f"🛒 *Direct Link*: {query if query.startswith('http') else f'https://www.amazon.in/s?k={urllib.parse.quote(query)}'}"
                )
                print(f"[PriceTracker] Deal Alert: {query} at ₹{curr_price}")
                send_telegram_message(alert_msg, chat_id=chat_id)
                triggered.append(query)

    return triggered


def _tracker_worker(interval_seconds: int = 1800):
    global _TRACKER_ACTIVE
    print(f"[PriceTracker] 📉 Smart Price Drop Tracker active (checking every {interval_seconds}s)...")

    while _TRACKER_ACTIVE:
        try:
            check_all_price_watches()
        except Exception as e:
            print(f"[PriceTracker] Loop note: {e}")
        time.sleep(interval_seconds)


def start_price_tracker(interval_seconds: int = 1800) -> str:
    global _TRACKER_ACTIVE
    if _TRACKER_ACTIVE:
        return "Price tracker is already active."

    _TRACKER_ACTIVE = True
    threading.Thread(target=_tracker_worker, args=(interval_seconds,), daemon=True).start()
    return "Smart Price Drop Tracker STARTED."


def price_tracker_action(data: dict) -> str:
    action = data.get("action", "add").lower().strip()
    query = data.get("item", "") or data.get("url", "") or data.get("query", "")
    target_price = float(data.get("price", 0) or data.get("target_price", 0))
    chat_id = data.get("chat_id")

    if action == "add":
        if not query or target_price <= 0:
            return "Please specify product name/URL and target_price."
        return add_price_watch(query, target_price, chat_id=chat_id)
    elif action == "check":
        deals = check_all_price_watches()
        return f"Checked price watches. Deals triggered: {len(deals)}"
    elif action == "start":
        return start_price_tracker()

    return f"Active price watches count: {len(_load_watches())}"


if __name__ == "__main__":
    print("--- PriceTracker Self-Test ---")
    print(add_price_watch("Sony Headphones", 1500.0))
