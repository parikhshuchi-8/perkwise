import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS offer_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_name TEXT NOT NULL,
    issuer TEXT NOT NULL,
    source_url TEXT,
    status TEXT,
    confidence TEXT,
    estimated_value REAL,
    minimum_spend REAL,
    spend_window_months INTEGER,
    annual_fee_detected REAL,
    content_hash TEXT,
    raw_excerpt TEXT,
    error TEXT,
    offer_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    needs_review INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_offer_snapshots_card_created
ON offer_snapshots(card_name, created_at DESC);

CREATE TABLE IF NOT EXISTS scrape_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    generated_at TEXT NOT NULL,
    source TEXT NOT NULL,
    offer_count INTEGER NOT NULL,
    low_confidence_count INTEGER NOT NULL,
    failed_count INTEGER NOT NULL
);
"""


def connect(db_path):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def normalize_confidence(offer):
    confidence_text = (offer.get("source_confidence") or "").lower()
    if confidence_text.startswith("high"):
        return "high"
    if confidence_text.startswith("medium"):
        return "medium"
    return "low"


def should_review(offer, error=None):
    status = offer.get("status")
    confidence = normalize_confidence(offer)
    return int(bool(error) or status in {"needs_review", "scrape_failed"} or confidence == "low")


def save_offer_payload(db_path, payload):
    generated_at = payload.get("generated_at") or datetime.now(timezone.utc).isoformat()
    offers = payload.get("offers", [])
    low_confidence_count = 0
    failed_count = 0

    with connect(db_path) as connection:
        for item in offers:
            offer = item.get("current_offer", {})
            confidence = normalize_confidence(offer)
            needs_review = should_review(offer, item.get("error"))
            low_confidence_count += int(confidence == "low" or needs_review)
            failed_count += int(bool(item.get("error")) or offer.get("status") == "scrape_failed")
            connection.execute(
                """
                INSERT INTO offer_snapshots (
                    card_name, issuer, source_url, status, confidence, estimated_value,
                    minimum_spend, spend_window_months, annual_fee_detected, content_hash,
                    raw_excerpt, error, offer_json, created_at, needs_review
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.get("card_name"),
                    item.get("issuer"),
                    offer.get("source_url") or item.get("source"),
                    offer.get("status"),
                    confidence,
                    offer.get("estimated_value"),
                    offer.get("minimum_spend"),
                    offer.get("spend_window_months"),
                    offer.get("annual_fee_detected"),
                    offer.get("content_hash"),
                    offer.get("raw_excerpt"),
                    item.get("error"),
                    json.dumps(offer),
                    generated_at,
                    needs_review,
                ),
            )
        connection.execute(
            """
            INSERT INTO scrape_runs (generated_at, source, offer_count, low_confidence_count, failed_count)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                generated_at,
                payload.get("source", "public_page_scraper"),
                len(offers),
                low_confidence_count,
                failed_count,
            ),
        )


def latest_offers(db_path):
    db_path = Path(db_path)
    if not db_path.exists():
        return {}
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT offer_snapshots.*
            FROM offer_snapshots
            JOIN (
                SELECT card_name, MAX(id) AS max_id
                FROM offer_snapshots
                GROUP BY card_name
            ) latest ON offer_snapshots.id = latest.max_id
            ORDER BY offer_snapshots.card_name
            """
        ).fetchall()
    offers = {}
    for row in rows:
        offer = json.loads(row["offer_json"])
        offer["database_review_status"] = "needs_review" if row["needs_review"] else "accepted"
        offer["database_confidence"] = row["confidence"]
        offers[row["card_name"]] = offer
    return offers


def review_queue(db_path):
    db_path = Path(db_path)
    if not db_path.exists():
        return []
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT card_name, issuer, source_url, status, confidence, estimated_value,
                   minimum_spend, raw_excerpt, error, created_at
            FROM offer_snapshots
            WHERE needs_review = 1
            ORDER BY id DESC
            LIMIT 50
            """
        ).fetchall()
    return [dict(row) for row in rows]


def latest_run(db_path):
    db_path = Path(db_path)
    if not db_path.exists():
        return None
    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM scrape_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row else None
