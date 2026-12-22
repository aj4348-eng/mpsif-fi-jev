"""Issuer credit scorecard: Jev scores qualitative credit dimensions from the latest
annual report; leverage and coverage come from XBRL figures in code; weights live here.

Usage:
  .venv/bin/python scorecard.py                  # every issuer in holdings.json
  .venv/bin/python scorecard.py --tickers OXY M
"""

import argparse
import datetime as dt
import json
import re
from pathlib import Path

from typesafe_sdk import Noul, Score

import edgar
from jev_client import make_client

ROOT = Path(__file__).parent
OUT = ROOT / "reports"
SECTION_CHARS = 28_000

# Weight of each dimension in the composite (IC can change these without rerunning Jev).
WEIGHTS = {"business_durability": 0.25, "financial_policy": 0.25, "liquidity": 0.20,
           "refinancing_risk": 0.15, "event_risk": 0.15}
# Dimensions where a higher Jev level is worse for bondholders; flipped before weighting.
INVERTED = {"refinancing_risk", "event_risk"}

QUESTIONS = {
    "business_durability": Score(
        instructions="How durable is the issuer's business, based on `business` and `liquidity`?",
        criteria=[
            "Weak or declining business; heavy competition, secular decline or very volatile earnings",
            "Cyclical or exposed business with modest competitive advantages",
            "Solid, established business with some cyclicality",
            "Very durable business; market leader with stable, diversified earnings",
        ],
    ),
    "financial_policy": Score(
        instructions="How does management's financial policy in `liquidity` treat bondholders?",
        criteria=[
            "Aggressive; debt-funded buybacks, dividends or acquisitions, rising leverage",
            "Leans toward shareholders; payouts take priority over debt reduction",
            "Balanced; payouts funded from free cash flow, leverage held steady",
            "Conservative; prioritises debt reduction or a stated leverage or rating target",
        ],
    ),
    "liquidity": Score(
        instructions="How strong is the issuer's liquidity in `liquidity`: cash, credit lines and cash flow against near-term needs?",
        criteria=[
            "Tight; relies on new financing or asset sales to meet obligations",
            "Adequate but thin; limited headroom",
            "Comfortable; cash and undrawn credit lines cover near-term needs",
            "Very strong; large cash balance, undrawn facilities and strong free cash flow",
        ],
    ),
    "refinancing_risk": Score(
        instructions="How much refinancing risk does `liquidity` show from debt maturing in the next two years?",
        criteria=[
            "Minimal; little debt due soon, or easily covered by cash",
            "Manageable maturities with clear funding sources",
            "Meaningful maturities that depend on market access",
            "Large near-term maturities with uncertain refinancing",
        ],
    ),
    "event_risk": Score(
        instructions="How exposed is the issuer to events that could hurt bondholders, such as large acquisitions, leveraged buyouts, spin-offs, major litigation or regulatory action, based on `business` and `liquidity`?",
        criteria=[
            "Low; no meaningful event risk mentioned",
            "Some; routine litigation or small acquisitions",
            "Elevated; pending large transaction, major litigation or regulatory threat",
            "High; a transaction or legal or regulatory event that could materially raise leverage or impair the business",
        ],
    ),
    "leverage_target": Noul(instructions="Does `liquidity` state a specific leverage target, debt reduction goal or credit rating the issuer aims to keep?"),
    "going_concern": Noul(instructions="Does the text raise substantial doubt about the issuer's ability to continue as a going concern?"),
}

XBRL_TAGS = {
    "debt_total": ["LongTermDebt", "DebtInstrumentCarryingAmount"],  # includes the current portion
    "debt_noncurrent": ["LongTermDebtNoncurrent"],
    "debt_current": ["LongTermDebtCurrent", "DebtCurrent"],
    "operating_income": ["OperatingIncomeLoss"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet"],
    "interest": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
}


def annual_report(ticker: str) -> tuple[dict, str] | None:
    metas = edgar.recent_8ks(ticker, 1, ("10-K", "20-F"))
    if not metas:
        return None
    meta = metas[0]
    url = f"https://www.sec.gov/Archives/edgar/data/{int(meta['cik'])}/{meta['accession'].replace('-', '')}/{meta['primary_doc']}"
    return meta, edgar.html_to_text(edgar._get(url).text)


def section(text: str, start: str, end: str) -> str:
    """Longest span from a `start` heading to the next `end` heading (skips the table of contents)."""
    best = ""
    for m in re.finditer(start, text, re.I):
        stop = re.search(end, text[m.end():], re.I)
        span = text[m.start(): m.end() + (stop.start() if stop else SECTION_CHARS)]
        if len(span) > len(best):
            best = span
    return best[:SECTION_CHARS]


def _full_year(u: dict) -> bool:
    """Balance-sheet values have no start date; flows must cover roughly twelve months."""
    if "start" not in u:
        return True
    return (dt.date.fromisoformat(u["end"]) - dt.date.fromisoformat(u["start"])).days >= 330


def latest_annual(facts: dict, tags: list[str]) -> tuple[str, float] | None:
    """Most recent full-year (or year-end) value across all candidate tags, as (end date, value)."""
    best = None
    for tag in tags:
        for u in facts.get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", []):
            if u.get("form") in ("10-K", "20-F") and _full_year(u):
                key = (u["end"], u.get("filed", ""))
                if best is None or key > best[0]:
                    best = (key, u["val"])
    return (best[0][0], best[1]) if best else None


def metrics(cik: str) -> dict:
    """Approximate debt/EBITDA and EBITDA/interest. Values older than the latest fiscal year are dropped."""
    try:
        facts = edgar._get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()["facts"]
    except Exception:
        return {}
    raw = {k: latest_annual(facts, tags) for k, tags in XBRL_TAGS.items()}
    if not raw["operating_income"]:
        return {}
    fy_end = dt.date.fromisoformat(raw["operating_income"][0])
    if (dt.date.today() - fy_end).days > 550:  # e.g. IFRS filers whose us-gaap facts stopped years ago
        return {}
    v = {k: (x[1] if x and abs((dt.date.fromisoformat(x[0]) - fy_end).days) <= 31 else None) for k, x in raw.items()}
    if v["debt_total"]:
        debt = v["debt_total"]
    elif v["debt_noncurrent"]:
        debt = v["debt_noncurrent"] + (v["debt_current"] or 0)
    else:
        debt = None
    ebitda = v["operating_income"] + v["da"] if v["da"] is not None else None
    return {
        "fiscal_year_end": str(fy_end),
        "debt_to_ebitda": round(debt / ebitda, 1) if debt and ebitda and ebitda > 0 else None,
        "ebitda_to_interest": round(ebitda / v["interest"], 1) if ebitda and ebitda > 0 and v["interest"] else None,
    }


def composite(answers: dict) -> float:
    """0-100, higher is stronger credit. Each Score is scaled to 0-1 by its top level."""
    total = 0.0
    for dim, w in WEIGHTS.items():
        a = answers[dim]
        x = a.score / (len(a.legend) - 1)
        total += w * (1 - x if dim in INVERTED else x)
    return round(100 * total, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", nargs="*")
    args = ap.parse_args()
    holdings = json.loads((ROOT / "holdings.json").read_text())["holdings"]
    if args.tickers:
        holdings = [h for h in holdings if h["ticker"] in {t.upper() for t in args.tickers}]

    jev = make_client()
    rows = []
    for h in holdings:
        got = annual_report(h["ticker"])
        if not got:
            print(f"{h['ticker']:5} no 10-K/20-F found")
            continue
        meta, text = got
        business = section(text, r"Item\s*1\.?\s*Business|Item\s*4\.?\s*Information on the Company",
                           r"Item\s*1A|Item\s*4A|Item\s*5")[:10_000]
        liquidity = section(text, r"Liquidity and Capital Resources", r"Quantitative and Qualitative Disclosures|Item\s*7A|Item\s*6")
        if len(liquidity) < 2_000:
            print(f"{h['ticker']:5} {meta['form']} {meta['filed']} liquidity section not found (annual report likely in an exhibit); skipped")
            continue
        state = {"issuer": {"name": meta["company"], "ticker": h["ticker"], "sleeve": h["sleeve"]},
                 "report": {"form": meta["form"], "filed": meta["filed"]},
                 "business": business, "liquidity": liquidity}
        a = jev.system_one(state, QUESTIONS).answers
        row = {"ticker": h["ticker"], "sleeve": h["sleeve"], "bucket": h["bucket"],
               "form": meta["form"], "filed": meta["filed"],
               **{d: round(a[d].score, 2) for d in WEIGHTS},
               "min_confidence": round(min(a[d].confidence for d in WEIGHTS), 2),
               "leverage_target": round(a["leverage_target"].noul, 2),
               "going_concern": round(a["going_concern"].noul, 2),
               "composite": composite(a), **metrics(meta["cik"])}
        rows.append(row)
        print(f"{h['ticker']:5} {meta['form']} {meta['filed']} composite={row['composite']} "
              f"lev={row.get('debt_to_ebitda')} cov={row.get('ebitda_to_interest')}")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    OUT.mkdir(exist_ok=True)
    (OUT / f"scorecard-{stamp}.json").write_text(json.dumps(rows, indent=1))
    lines = ["# Issuer credit scorecard", "",
             "Composite 0-100 (higher = stronger credit), weights: " + ", ".join(f"{k} {v:.0%}" for k, v in WEIGHTS.items()) + ".",
             "Dimension scores are Jev levels (0 = worst for durability, policy and liquidity; 0 = best for refinancing and event risk).",
             "Leverage and coverage are GAAP and unadjusted, from XBRL (debt / (operating income + D&A)); n/a = not tagged. Check against company-reported figures.", "",
             "| Issuer | Sleeve | Composite | Durability | Fin. policy | Liquidity | Refi risk | Event risk | Min conf | Lev. target | Debt/EBITDA | EBITDA/int |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["composite"]):
        lines.append(f"| {r['ticker']} | {r['sleeve']} ({r['bucket']}) | {r['composite']} | {r['business_durability']} | "
                     f"{r['financial_policy']} | {r['liquidity']} | {r['refinancing_risk']} | {r['event_risk']} | "
                     f"{r['min_confidence']} | {r['leverage_target']} | {r.get('debt_to_ebitda') or 'n/a'} | {r.get('ebitda_to_interest') or 'n/a'} |")
    (OUT / f"scorecard-{stamp}.md").write_text("\n".join(lines) + "\n")
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    main()
