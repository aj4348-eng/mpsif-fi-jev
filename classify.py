"""Classify a new holding automatically: sleeve, IG/HY bucket, and estimates where the sheet has none.

Used by sync_book.py when a symbol appears in the Positions tab with no `securities` entry.
Rules handle cash; Jev judges everything else from the Fidelity description and the fund's
name from Yahoo. Every guess is stored with `"auto": true` and Jev's confidence, and shown in
book.py, so a wrong classification is visible rather than silent.

Usage (check the classifier against the current holdings):
  .venv/bin/python classify.py
"""

import datetime as dt

import httpx
from typesafe_sdk import Choice, Score

from jev_client import make_client

SLEEVES = {
    "treasuries": "U.S. Treasury bills, notes, bonds or TIPS, or a fund holding only these",
    "mbs": "Agency mortgage-backed securities, or a fund holding them",
    "structured": "CLOs, ABS or CMBS, or a fund holding these securitized products",
    "us_corporate": "U.S. corporate bonds, investment grade or high yield, as an individual bond or a fund",
    "em": "Emerging-market government or corporate debt",
    "cash": "A money-market fund or cash",
    "other": "Anything else: stocks, municipal bonds, developed-market international bonds, commodities",
}
BUCKETS = {
    "GOV": "U.S. Treasury or U.S. government-guaranteed agency debt only, including agency MBS; not foreign or emerging-market governments",
    "IG": "Investment-grade credit (rated BBB-/Baa3 or higher), including AAA CLO tranches",
    "HY": "High-yield credit (rated BB+/Ba1 or lower)",
    "MIXED": "A fund holding substantial amounts of both investment-grade and high-yield debt, such as an emerging-market government or corporate bond fund",
    "CASH": "Money-market fund or cash",
}
HY_LEVELS = [("Mostly investment grade, about 20% high yield", 0.2),
             ("Roughly half high yield", 0.5),
             ("Mostly high yield, about 80%", 0.8)]
DURATION_LEVELS = [("Under 1 year: bills, floating-rate notes, floating-rate CLOs or cash", 0.3),
                   ("1 to 3 years: short-term", 2.0),
                   ("3 to 5 years", 4.0),
                   ("5 to 7 years: intermediate", 6.0),
                   ("7 to 10 years", 8.5),
                   ("10 to 20 years", 13.0),
                   ("Over 20 years: long-term", 18.0)]

QUESTIONS = {
    "sleeve": Choice(instructions="Which part of a U.S. fixed income portfolio does `holding` belong to?", criteria=SLEEVES),
    "bucket": Choice(instructions="What is the credit quality of `holding`?", criteria=BUCKETS),
    "hy_share": Score(instructions="If `holding` is a fund mixing investment-grade and high-yield debt, how much of it is high yield?",
                      criteria=[lvl for lvl, _ in HY_LEVELS]),
    "duration": Score(instructions="What is the typical interest-rate duration of `holding`?",
                      criteria=[lvl for lvl, _ in DURATION_LEVELS]),
}


def _yahoo_name(symbol: str) -> dict:
    """Fund name and instrument type from Yahoo's chart metadata; empty if Yahoo doesn't know the symbol."""
    try:
        r = httpx.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params={"range": "5d", "interval": "1d"},
                      headers={"User-Agent": "Mozilla/5.0"}, timeout=20, follow_redirects=True)
        r.raise_for_status()
        meta = r.json()["chart"]["result"][0]["meta"]
        return {"fund_name": meta.get("longName") or meta.get("shortName"), "instrument_type": meta.get("instrumentType")}
    except Exception:
        return {}


def _expected(levels: list[tuple[str, float]], answer) -> float:
    return sum(p * levels[int(k)][1] for k, p in answer.probabilities.items())


def classify(row: dict, client=None) -> dict:
    """Return a `securities` entry for `row`. Raises if Jev can't be reached; the caller keeps the holding unmapped."""
    state = {"holding": {"symbol": row["symbol"], "fidelity_description": row.get("description", ""), **_yahoo_name(row["symbol"])}}
    answers = (client or make_client()).system_one(state, QUESTIONS).answers
    sleeve, bucket = answers["sleeve"], answers["bucket"]
    meta = {
        "name": state["holding"].get("fund_name") or row.get("description") or row["symbol"],
        "sleeve": sleeve.choice,
        "bucket": bucket.choice,
        "auto": True,
        "auto_confidence": round(min(sleeve.confidence, bucket.confidence), 2),
        "auto_classified_at": dt.date.today().isoformat(),
    }
    # Emerging-market debt is never U.S. government credit; EM funds mix IG and HY.
    if sleeve.choice == "em" and meta["bucket"] in ("GOV", "CASH"):
        meta["bucket"] = "MIXED"
    if meta["bucket"] == "MIXED":
        meta["hy_share"] = round(_expected(HY_LEVELS, answers["hy_share"]), 2)  # replaced if a factsheet figure is entered
        meta["hy_share_estimated"] = True
    if meta["auto_confidence"] < 0.6:
        meta["auto_low_confidence"] = True  # shown in book.py so someone checks it
    if bucket.choice == "CASH" or sleeve.choice == "cash":
        meta.update(sleeve="cash", bucket="CASH", duration=0.0)
    elif row.get("duration") is None:
        meta["duration"] = round(_expected(DURATION_LEVELS, answers["duration"]), 2)
        meta["duration_estimated"] = True
    return meta


if __name__ == "__main__":
    import json
    from pathlib import Path

    import sync_book

    book = json.loads((Path(__file__).parent / "book.json").read_text())
    rows, _, _ = sync_book.read_sheet()
    client = make_client()
    print(f"{'symbol':6} {'mapped as':24} {'Jev says':24} conf  hy_share  dur_est")
    for row in rows:
        known = book["securities"].get(row["symbol"], {})
        got = classify({**row, "duration": None}, client)
        same = (got["sleeve"], got["bucket"]) == (known.get("sleeve"), known.get("bucket"))
        print(f"{row['symbol']:6} {known.get('sleeve','?') + '/' + known.get('bucket','?'):24} "
              f"{got['sleeve'] + '/' + got['bucket']:24} {got['auto_confidence']:.2f}  {got.get('hy_share', '-'):<8} "
              f"{got.get('duration', '-'):<6} (sheet {row.get('duration', '-')})  {'OK' if same else 'DIFFERENT'}")
