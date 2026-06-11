from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from offer_scraper import refresh_offers


if __name__ == "__main__":
    payload = refresh_offers(
        ROOT / "static" / "cards.json",
        ROOT / "static" / "live_offers.json",
        ROOT / "data" / "offers.sqlite3",
    )
    print(f"Updated {len(payload['offers'])} offers at {payload['generated_at']}")
