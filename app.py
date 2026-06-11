from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import json
from pathlib import Path
from offer_scraper import refresh_offers
from offer_store import latest_offers, latest_run, review_queue

app = Flask(__name__)
app.secret_key = "dev-secret-change-before-production"

BASE_DIR = Path(__file__).parent
CARDS_PATH = BASE_DIR / "static" / "cards.json"
LIVE_OFFERS_PATH = BASE_DIR / "static" / "live_offers.json"
OFFERS_DB_PATH = BASE_DIR / "data" / "offers.sqlite3"

CATEGORY_ALIASES = {
    "groceries": ["groceries", "supermarkets"],
    "transportation": ["transportation", "gas", "ev_charging", "transit"],
    "events_concerts": ["events_concerts", "entertainment"],
    "restaurants": ["restaurants", "dining"],
    "utilities": ["utilities"],
    "rent": ["rent"],
    "shopping": ["shopping", "retail"],
    "healthcare": ["healthcare"],
    "travel": ["travel", "flights", "hotels"],
}


def load_live_offers():
    db_offers = latest_offers(OFFERS_DB_PATH)
    if db_offers:
        return db_offers
    if not LIVE_OFFERS_PATH.exists():
        return {}
    with LIVE_OFFERS_PATH.open() as f:
        payload = json.load(f)
    return {offer["card_name"]: offer for offer in payload.get("offers", [])}


def load_cards():
    with CARDS_PATH.open() as f:
        cards = json.load(f)
    live_offers = load_live_offers()
    for card in cards:
        live_offer = live_offers.get(card["name"])
        if live_offer:
            card["current_offer"] = live_offer.get("current_offer", live_offer)
    return cards


def to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_credit_band(score):
    score = int(to_float(score, 0))
    if score >= 760:
        return "excellent"
    if score >= 700:
        return "good"
    if score >= 660:
        return "fair"
    if score >= 580:
        return "building"
    return "limited"


def eligibility_score(card, profile):
    score = int(to_float(profile.get("credit_score"), 0))
    income = to_float(profile.get("annual_income"), 0)
    fee_ok = profile.get("annual_fee_ok") == "yes"
    max_fee = to_float(profile.get("max_annual_fee"), 0)

    eligible = True
    reasons = []

    if score < card["min_credit_score"]:
        eligible = False
        reasons.append(f"Credit score below modeled minimum ({card['min_credit_score']}).")
    if income < card["min_income"]:
        eligible = False
        reasons.append(f"Income below modeled minimum (${card['min_income']:,}).")
    if card["annual_fee"] > 0 and not fee_ok:
        eligible = False
        reasons.append("User does not want an annual fee.")
    if card["annual_fee"] > max_fee:
        eligible = False
        reasons.append("Annual fee exceeds user budget.")

    margin = max(0, min(25, (score - card["min_credit_score"]) / 4))
    income_margin = max(0, min(15, (income - card["min_income"]) / 3000))
    return eligible, round(60 + margin + income_margin if eligible else max(0, 50 + margin + income_margin), 1), reasons


def estimated_value(card, profile):
    spending = profile.get("monthly_spending", {})
    increased = set(profile.get("increase_categories", []))
    monthly_rewards = 0.0
    category_breakdown = {}

    for category, amount in spending.items():
        amount = to_float(amount, 0)
        modeled_amount = amount * (1.2 if category in increased else 1.0)
        best_multiplier = card["base_rate"]
        for alias in CATEGORY_ALIASES.get(category, [category]):
            best_multiplier = max(best_multiplier, card["multipliers"].get(alias, card["base_rate"]))
        monthly_rewards += modeled_amount * best_multiplier / 100
        category_breakdown[category] = round(modeled_amount * best_multiplier / 100, 2)

    return round(monthly_rewards * 12 + card.get("annual_credits_value", 0) - card["annual_fee"], 2), category_breakdown


def current_offer_fit(card, profile):
    offer = card.get("current_offer", {})
    if not offer:
        return {
            "score": 0,
            "unlocked_value": 0,
            "projected_spend": 0,
            "spend_gap": 0,
            "can_unlock": False,
            "reason": "No tracked offer is attached to this card yet."
        }

    spending = profile.get("monthly_spending", {})
    monthly_total = sum(to_float(amount, 0) for amount in spending.values())
    window = int(to_float(offer.get("spend_window_months"), 3))
    projected_spend = monthly_total * window + to_float(profile.get("upcoming_large_purchase"), 0)
    required_spend = to_float(offer.get("minimum_spend"), 0)
    can_unlock = required_spend == 0 or projected_spend >= required_spend
    spend_gap = max(0, required_spend - projected_spend)

    score = 45
    if offer.get("status") == "elevated":
        score += 20
    if offer.get("urgency") == "expiring_soon":
        score += 12
        if profile.get("apply_timing") in {"soon", "this_month"}:
            score += 8
        if profile.get("apply_timing") == "researching":
            score -= 8
    if can_unlock:
        score += 18

    goals = set(profile.get("goals", [])) | set(profile.get("increase_categories", []))
    if goals.intersection(set(offer.get("tags", []))):
        score += 10

    unlocked_value = to_float(offer.get("estimated_value"), 0) if can_unlock else 0
    reason = "Projected spend can unlock this tracked offer." if can_unlock else f"Projected spend is ${spend_gap:,.0f} short of the offer requirement."
    return {
        "score": min(100, score),
        "unlocked_value": round(unlocked_value, 2),
        "projected_spend": round(projected_spend, 2),
        "spend_gap": round(spend_gap, 2),
        "can_unlock": can_unlock,
        "reason": reason
    }


def lifestyle_score(card, profile):
    goals = set(profile.get("goals", [])) | set(profile.get("increase_categories", []))
    matches = 0
    for tag in card.get("best_for", []):
        if tag in goals:
            matches += 1
    # add organic match by high spend categories
    spending = profile.get("monthly_spending", {})
    top_categories = sorted(spending, key=lambda k: to_float(spending[k], 0), reverse=True)[:3]
    for top in top_categories:
        for alias in CATEGORY_ALIASES.get(top, [top]):
            if card["multipliers"].get(alias, 0) >= 3:
                matches += 1
                break
    return min(100, 45 + matches * 12)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/survey")
def survey():
    return render_template("survey.html")


@app.route("/learn")
def learn():
    return render_template("learn.html")


@app.route("/admin/offers")
def admin_offers():
    return render_template("admin_offers.html")


@app.route("/results")
def results():
    if not session.get("survey_complete"):
        return redirect(url_for("survey"))
    return render_template("results.html")


@app.route("/api/cards")
def cards():
    return jsonify(load_cards())


@app.route("/api/offers")
def offers():
    payload = {"source": "database", "latest_run": latest_run(OFFERS_DB_PATH), "review_queue": review_queue(OFFERS_DB_PATH)}
    if LIVE_OFFERS_PATH.exists():
        with LIVE_OFFERS_PATH.open() as f:
            payload["json_feed"] = json.load(f)
    return jsonify(payload)


@app.route("/api/offers/refresh", methods=["POST"])
def refresh_live_offers():
    payload = refresh_offers(CARDS_PATH, LIVE_OFFERS_PATH, OFFERS_DB_PATH)
    return jsonify(payload)


@app.route("/api/recommendations", methods=["POST"])
def recommendations():
    profile = request.get_json(force=True)
    session["survey_complete"] = True
    cards = load_cards()
    ranked = []
    for card in cards:
        eligible, preapproval, reasons = eligibility_score(card, profile)
        net_value, breakdown = estimated_value(card, profile)
        fit = lifestyle_score(card, profile)
        offer_fit = current_offer_fit(card, profile)
        first_year_value = net_value + offer_fit["unlocked_value"]
        total = round((first_year_value / 28) + (fit * 0.42) + (preapproval * 0.28) + (offer_fit["score"] * 0.30), 1)
        ranked.append({
            **card,
            "modeled_eligible": eligible,
            "preapproval_score": preapproval,
            "eligibility_reasons": reasons,
            "estimated_annual_value": net_value,
            "first_year_optimized_value": round(first_year_value, 2),
            "category_breakdown": breakdown,
            "lifestyle_score": fit,
            "current_offer_fit": offer_fit,
            "total_score": total,
            "credit_band": normalize_credit_band(profile.get("credit_score"))
        })
    ranked.sort(key=lambda x: (x["modeled_eligible"], x["total_score"]), reverse=True)
    return jsonify({"profile": profile, "cards": ranked})


if __name__ == "__main__":
    app.run(debug=True)
