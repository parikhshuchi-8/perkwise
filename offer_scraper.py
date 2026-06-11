import hashlib
import html
import json
import re
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from offer_store import save_offer_payload


USER_AGENT = "PerkwisePrototype/0.1 (+educational local prototype)"
POINT_VALUE = 0.01


class VisibleTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = False
        self.meta_descriptions = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip = True
        if tag == "title":
            self._in_title = True
        if tag == "meta" and attrs.get("name", "").lower() == "description":
            self.meta_descriptions.append(attrs.get("content", ""))

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip = False
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return
        if self._in_title:
            self.title += f" {text}"
        if not self.skip:
            self.parts.append(text)

    def text(self):
        joined = " ".join([self.title, *self.meta_descriptions, *self.parts])
        return normalize_text(html.unescape(joined))


def normalize_text(text):
    return re.sub(r"\s+", " ", text or "").strip()


def money_to_number(value):
    return float(value.replace(",", "").replace("$", ""))


def fetch_text(url, timeout=18):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(2_000_000)
    parser = VisibleTextParser()
    parser.feed(raw.decode("utf-8", errors="ignore"))
    return parser.text()


def find_largest(pattern, text, minimum=0):
    matches = []
    for match in re.finditer(pattern, text, re.IGNORECASE):
        try:
            value = money_to_number(match.group(1))
        except (IndexError, ValueError):
            continue
        if value >= minimum:
            matches.append(value)
    return max(matches) if matches else 0


def extract_bonus(text):
    if re.search(r"cash\s*back\s+match|cashback\s+match|match\s+all\s+the\s+cash\s+back", text, re.IGNORECASE):
        return {
            "kind": "match",
            "headline": "Cash back match offer",
            "estimated_value": 300,
            "detected_amount": 0,
        }
    points = find_largest(r"(\d{2,3},?\d{3,})\s+(?:bonus\s+)?(?:points|miles)", text, 10_000)
    cash = find_largest(r"\$(\d{2,4}(?:,\d{3})?)\s+(?:cash\s+rewards\s+bonus|bonus|statement credit)", text, 50)
    if points:
        return {
            "kind": "points",
            "headline": f"{int(points):,} point welcome offer",
            "estimated_value": round(points * POINT_VALUE, 2),
            "detected_amount": int(points),
        }
    if cash:
        return {
            "kind": "cash",
            "headline": f"${int(cash):,} cash welcome offer",
            "estimated_value": round(cash, 2),
            "detected_amount": int(cash),
        }
    return None


def extract_minimum_spend(text):
    patterns = [
        r"spend\s+\$(\d{3,5}(?:,\d{3})?)\s+(?:on purchases\s+)?(?:in|within|during|over)\s+(?:the\s+)?(?:first\s+)?(\d{1,2})\s+months",
        r"after\s+you\s+spend\s+\$(\d{3,5}(?:,\d{3})?)\s+(?:on purchases\s+)?(?:in|within|during|over)\s+(?:the\s+)?(?:first\s+)?(\d{1,2})\s+months",
        r"\$(\d{3,5}(?:,\d{3})?)\s+(?:in|within)\s+(?:the\s+)?(?:first\s+)?(\d{1,2})\s+months",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return money_to_number(match.group(1)), int(match.group(2))
    return 0, 3


def extract_annual_fee(text, fallback):
    match = re.search(r"\$(\d{1,3}(?:,\d{3})?)\s+annual\s+fee", text, re.IGNORECASE)
    if not match:
        return fallback
    return money_to_number(match.group(1))


def excerpt_around_bonus(text, bonus):
    if not bonus:
        return text[:260]
    needle = str(bonus["detected_amount"])
    if bonus["kind"] == "cash":
        needle = f"${needle}"
    index = text.find(needle)
    if index == -1:
        index = text.lower().find("welcome")
    if index == -1:
        return text[:260]
    start = max(0, index - 120)
    end = min(len(text), index + 260)
    return text[start:end]


def build_scraped_offer(card, text):
    fallback = card.get("current_offer", {})
    bonus = extract_bonus(text)
    minimum_spend, window = extract_minimum_spend(text)
    annual_fee = extract_annual_fee(text, card.get("annual_fee", 0))
    checked = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if bonus:
        confidence = "High" if minimum_spend else "Medium"
        estimated_value = bonus["estimated_value"]
        name = bonus["headline"]
        status = "scraped"
    else:
        confidence = "Low"
        estimated_value = fallback.get("estimated_value", 0)
        name = fallback.get("name", "Scraped offer needs review")
        status = "needs_review"

    return {
        "name": name,
        "status": status,
        "urgency": fallback.get("urgency", "standard"),
        "estimated_value": estimated_value,
        "minimum_spend": minimum_spend or fallback.get("minimum_spend", 0),
        "spend_window_months": window or fallback.get("spend_window_months", 3),
        "expires": "Issuer terms vary",
        "last_checked": checked,
        "source_confidence": f"{confidence} scraper confidence; verify issuer terms",
        "tags": fallback.get("tags", card.get("best_for", [])),
        "annual_fee_detected": annual_fee,
        "source_url": card.get("source"),
        "raw_excerpt": normalize_text(excerpt_around_bonus(text, bonus)),
        "content_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
    }


def scrape_card(card):
    try:
        text = fetch_text(card["source"])
        offer = build_scraped_offer(card, text)
        error = None
    except Exception as exc:
        fallback = card.get("current_offer", {}).copy()
        fallback.update({
            "status": "scrape_failed",
            "last_checked": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "source_confidence": "Scrape failed; using existing demo/fallback data",
            "source_url": card.get("source"),
        })
        offer = fallback
        error = str(exc)

    return {
        "card_name": card["name"],
        "issuer": card["issuer"],
        "source": card.get("source"),
        "current_offer": offer,
        "error": error,
    }


def refresh_offers(cards_path, output_path, db_path=None, limit=None):
    cards_path = Path(cards_path)
    output_path = Path(output_path)
    with cards_path.open() as f:
        cards = json.load(f)

    selected = cards[:limit] if limit else cards
    offers = [scrape_card(card) for card in selected]
    payload = {
        "source": "public_page_scraper",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "offers": offers,
        "notes": [
            "Scraper output is estimated from public pages and should be verified before users apply.",
            "Targeted, logged-in, referral, and affiliate-only offers are intentionally not scraped.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w") as f:
        json.dump(payload, f, indent=2)
    if db_path:
        save_offer_payload(db_path, payload)
    return payload
