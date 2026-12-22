"""Book check against the mandate: sleeve weights, HY/IG band and duration vs the Agg.

Syncs book.json from the holdings sheet first, then does pure arithmetic; no Jev.

Usage:
  .venv/bin/python book.py
  .venv/bin/python book.py --no-sync
  .venv/bin/python book.py --since=2026-07-01   # stop-loss status over a back-test window
"""

import json
import sys
from collections import defaultdict

from sync_book import BOOK, hy_fraction, sync

book = json.loads(BOOK.read_text()) if "--no-sync" in sys.argv else sync()
pos = book["positions"]
total = sum(p["market_value"] for p in pos)
if book.get("unmapped"):
    left_out = sum(u["market_value"] for u in book["unmapped"])
    print(f"WARNING: {len(book['unmapped'])} unmapped position(s) (${left_out:,.0f}, {left_out / (total + left_out):.1%} of the book) "
          f"left out of the figures below: {', '.join(u['symbol'] for u in book['unmapped'])}")

# Single-name bonds carry the team sleeve name (sleeves.json); targets are set per asset class.
TARGET_GROUP = {"Energy": "us_corporate", "Healthcare": "us_corporate", "Consumer / Retail": "us_corporate",
                "Financials": "us_corporate", "Media & Technology": "us_corporate",
                "EM": "em", "Structured Products": "structured"}

sleeves = defaultdict(float)
for p in pos:
    sleeves[TARGET_GROUP.get(p["sleeve"], p["sleeve"])] += p["market_value"] / total

print(f"Total market value: ${total:,.0f}  (holdings per Fidelity export {book.get('holdings_as_of', 'n/a')})")
auto = [p for p in pos if p.get("auto")]
for p in auto:
    flags = [f for f, on in (("low confidence", p.get("auto_low_confidence")),
                             ("duration estimated", p.get("duration_estimated")),
                             ("HY share estimated", p.get("hy_share_estimated"))) if on]
    print(f"  Auto-classified: {p['symbol']} as {p['sleeve']}/{p['bucket']} (confidence {p['auto_confidence']:.2f}"
          + (f"; {', '.join(flags)}" if flags else "") + ")")
if book.get("sheet_problem"):
    print(f"WARNING: holdings sheet problem, using the last good book: {book['sheet_problem']}")
print()
print(f"{'Sleeve':14} {'Actual':>7} {'Target':>7} {'Gap':>7}")
for s, tgt in book["targets"].items():
    print(f"{s:14} {sleeves[s]:7.1%} {tgt:7.1%} {sleeves[s] - tgt:+7.1%}")
for s in sleeves:
    if s not in book["targets"]:
        print(f"{s:14} {sleeves[s]:7.1%} {'-':>7}")

credit = [p for p in pos if hy_fraction(p) is not None]
credit_mv = sum(p["market_value"] for p in credit)
hy = sum(p["market_value"] * hy_fraction(p) for p in credit) / credit_mv
# The 50% HY band is the mandate, not the stop-loss (stop-loss v3 restricts nothing in advance).
lo, hi = book["hy_share_band"]
hard_lo, hard_hi = book["hy_share_hard"]
if lo <= hy <= hi:
    status = "inside band"
elif hard_lo <= hy <= hard_hi:
    status = "outside the soft band: rebalance within 10 trading days"
else:
    status = "past the hard limit: rebalance immediately"
print(f"\nHY share of non-government sleeves: {hy:.1%} (mandate {book['hy_share_target']:.0%}; soft band {lo:.0%}-{hi:.0%}, "
      f"hard {hard_lo:.0%}-{hard_hi:.0%}) -> {status}")
print(f"HY as % of fund: {hy * credit_mv / total:.1%} (target {book['hy_share_target'] * (1 - book['targets']['treasuries'] - book['targets']['mbs']):.1%})")
estimated = [p["symbol"] for p in credit if p["bucket"] == "MIXED" and (p.get("_check") or p.get("hy_share_estimated"))]
if estimated:
    print(f"  Note: HY share of {', '.join(estimated)} is an automatic estimate; a factsheet figure in book.json replaces it.")

dur = sum(p["duration"] * p["market_value"] for p in pos) / total
print(f"\nApprox. duration: {dur:.1f}y vs Agg {book['agg_duration']:.1f}y (gap {dur - book['agg_duration']:+.1f}y)")
print("Contribution by position:")
width = max(len(p["symbol"]) for p in pos)
for p in sorted(pos, key=lambda p: -p["duration"] * p["market_value"]):
    print(f"  {p['symbol']:{width}} {p['market_value'] / total:6.1%} x {p['duration']:5.2f}y = {p['duration'] * p['market_value'] / total:.2f}y"
          f"  (as of {p.get('duration_as_of', 'n/a')})")

# Stop-loss v3: losses vs the Agg since the high-water mark (see loss_tracker.py).
print()
try:
    import loss_tracker
    since = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--since=")), None)
    print(loss_tracker.report(loss_tracker.run(since)))
except Exception as e:
    print(f"Stop-loss v3 status unavailable: {e}")
