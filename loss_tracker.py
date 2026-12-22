"""Stop-loss v3 loss tracker: fund vs. the Agg since the high-water mark, split into rates and credit.

Inputs
- Daily book snapshots from the holdings sheet (reports/snapshots/, written by sync_book.py).
- Dividend-adjusted daily prices from Yahoo Finance for ETFs, the Agg proxy (AGG) and peers.
  Single-name bonds use the sheet's daily prices (price only, no accrued interest).
- U.S. Treasury daily par yield curve (2, 5, 10, 30y), published the same day.
- FRED: ICE BofA option-adjusted spreads (IG, HY, EM), used only for the shadow measure; if FRED is
  unreachable the shadow is reported as unavailable and everything else still runs.

Method (all approximate; see report notes)
- Fund daily return = previous day's weights (latest snapshot on or before it) x each holding's return.
- Relative wealth = fund wealth / Agg wealth. Total loss = fall from its high-water mark since hwm_start.
- Rates return = -duration x yield change at the matching maturity (2/5/10/30y, interpolated), for the
  fund (per position) and the Agg; rates loss = cumulative relative rates return since the mark.
- Credit loss = total loss - rates loss (the residual).
- Shadow = spread duration x spread change since the mark (fund credit positions minus the Agg's
  credit share); triggers reviews only.

Usage:
  .venv/bin/python loss_tracker.py                 # from hwm_start in book.json
  .venv/bin/python loss_tracker.py --since 2026-09-01   # back-test window (uses earliest snapshot's shares)
  .venv/bin/python loss_tracker.py --notify        # email newly triggered levels to the fund (outbox only)
  .venv/bin/python loss_tracker.py --notify --send # actually send, via the Apps Script mailer

Triggers are formal at the Friday close (stop-loss v3 section 1). --notify evaluates the most recent
Friday close it hasn't evaluated yet (so a run missed over the weekend is caught up on Monday), waits
until FRED has that Friday's yields, and emails only levels newly passed since the last evaluation.
"""

import argparse
import bisect
import csv
import datetime as dt
import io
import json
import os
import sys
import time
from email.message import EmailMessage
from zoneinfo import ZoneInfo
from pathlib import Path

import httpx

import notify
import sync_book
from sync_book import hy_fraction

ROOT = Path(__file__).parent
BOOK = ROOT / "book.json"
SNAPSHOTS = ROOT / "reports" / "snapshots"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"
YIELDS = {2: "2 Yr", 5: "5 Yr", 10: "10 Yr", 30: "30 Yr"}  # columns of the Treasury's yield-curve file
TREASURY = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all"
SPREADS = {"IG": "BAMLC0A0CM", "HY": "BAMLH0A0HYM2", "EM": "BAMLEMCBPIOAS"}
STATE = ROOT / "reports" / "stoploss_state.json"  # last Friday evaluated and each level's last stage

ACTIONS = {
    "rates": ["Strategist memo reading the 10-year and 30-year moves; IC decides whether to keep the view",
              "Cut the duration gap vs. the Agg in half (pre-approved; faculty sign-off, execute in thirds over 5 days)",
              "Duration gap to 0.25 year or less, flat to the Agg (pre-approved); post-mortem"],
    "credit": ["IC review of the credit thesis",
               "Halve active credit risk: HY to 25% of the credit book, starting with positions under review (pre-approved)",
               "Credit sleeves to an Agg-like IG allocation, duration-matched (pre-approved)"],
    "fund": ["Joint IC review of both budgets",
             "Full reset to an Agg-tracking investment (pre-approved; faculty sign-off)"],
    "shadow": ["Review of the next credit stage (spread-based; no de-risk action)"],
    "sector": ["Analyst pair reports within 1 week", "IC halves the sleeve's active tilt"],
    "position": ["Analyst pair reports within 3 business days",
                 "Sell, unless the IC votes to hold with a written memo within 1 week"],
}

_http = httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})  # Yahoo needs a browser-style agent
_fred_http = httpx.Client(timeout=30, follow_redirects=True)  # FRED stalls on browser-style agents; use the default
UNMAPPED_WARN = 0.01  # warn when unmapped holdings exceed 1% of the book


# ---------- data ----------

def get(url: str, params: dict | None = None, tries: int = 4, client: httpx.Client = _http) -> httpx.Response:
    """GET with retries and backoff (5, 15, 45s): the 8:00 job often runs as the Mac wakes, before the network is up."""
    for attempt in range(tries):
        try:
            r = client.get(url, params=params)
            r.raise_for_status()
            return r
        except httpx.HTTPError:
            if attempt == tries - 1:
                raise
            time.sleep(5 * 3 ** attempt)

def yahoo_adjclose(symbol: str, start: dt.date) -> dict[str, float]:
    period1 = int(dt.datetime.combine(start - dt.timedelta(days=7), dt.time()).timestamp())
    r = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
            params={"period1": period1, "period2": int(dt.datetime.now().timestamp()), "interval": "1d", "events": "div"})
    res = r.json()["chart"]["result"][0]
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    return {dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat(): a
            for t, a in zip(res["timestamp"], adj) if a is not None}


def fred(series: str, start: dt.date) -> dict[str, float]:
    r = get(FRED, params={"id": series, "cosd": (start - dt.timedelta(days=10)).isoformat()}, tries=2, client=_fred_http)
    out = {}
    for row in list(csv.reader(io.StringIO(r.text)))[1:]:
        if len(row) == 2 and row[1] not in ("", "."):
            out[row[0]] = float(row[1])
    return out


def treasury_yields(start: dt.date) -> dict[int, dict[str, float]]:
    """Daily par yields from the Treasury, one file per year, keyed by maturity then ISO date."""
    out = {m: {} for m in YIELDS}
    for year in range(start.year if start.month > 1 else start.year - 1, dt.date.today().year + 1):
        r = get(TREASURY.format(year=year), params={"type": "daily_treasury_yield_curve",
                                                    "field_tdr_date_value": str(year), "page": "", "_format": "csv"})
        for row in csv.DictReader(io.StringIO(r.text)):
            mm, d, y = row["Date"].split("/")
            for m, col in YIELDS.items():
                if row.get(col):
                    out[m][f"{y}-{mm}-{d}"] = float(row[col])
    return out


def asof(series: dict[str, float], date: str) -> float | None:
    """Latest value on or before `date` (FRED and Yahoo calendars differ)."""
    keys = sorted(series)
    i = bisect.bisect_right(keys, date)
    return series[keys[i - 1]] if i else None


def snapshots() -> dict[str, list[dict]]:
    return {p.stem: json.loads(p.read_text())["positions"] for p in sorted(SNAPSHOTS.glob("*.json"))}


def yield_change(dur: float, y_prev: dict[int, float], y_now: dict[int, float]) -> float:
    """Yield change (percentage points) at the maturity matching `dur`, interpolated between 2/5/10/30y."""
    pts = sorted(YIELDS)
    d = min(max(dur, pts[0]), pts[-1])
    for lo, hi in zip(pts, pts[1:]):
        if lo <= d <= hi:
            f = (d - lo) / (hi - lo)
            chg = lambda m: y_now[m] - y_prev[m]
            return chg(lo) + f * (chg(hi) - chg(lo))
    return 0.0


# ---------- tracker ----------

def run(since: str | None = None, until: str | None = None) -> dict:
    book = json.loads(BOOK.read_text())
    cfg = book["stoploss"]
    securities = book["securities"]
    snaps = snapshots()
    if not snaps:
        raise SystemExit("No snapshots yet; run sync_book.py first.")
    start = since or cfg["hwm_start"]
    start_d = dt.date.fromisoformat(start)
    snap_dates = sorted(snaps)

    # Only mapped holdings are measured; unmapped ones are reported as a warning below.
    symbols = sorted({p["symbol"] for ps in snaps.values() for p in ps if p["symbol"] in securities})
    agg, peers = cfg["agg_proxy"], cfg["peers"]
    prices, sheet_priced, no_price = {}, [], set()
    for sym in sorted(set(symbols) | {agg, *peers.values()}):
        m = securities.get(sym, {})
        if m.get("bucket") == "CASH":
            prices[sym] = {}  # money market: zero return and zero duration
        elif "issuer_ticker" in m:
            sheet_priced.append(sym)  # single-name bonds use the sheet's daily prices
            prices[sym] = {d: p["price"] for d, ps in snaps.items() for p in ps if p["symbol"] == sym and p.get("price")}
        else:
            try:
                prices[sym] = yahoo_adjclose(sym, start_d)
            except httpx.HTTPStatusError as e:
                # Yahoo doesn't know a holding's ticker (typo or brand new): hold it out like an unmapped one.
                # The Agg proxy and peers must price, and network failures always stop the run.
                if sym in (agg, *peers.values()) or e.response.status_code != 404:
                    raise
                prices[sym], no_price = {}, no_price | {sym}
    yields = treasury_yields(start_d)
    try:
        spreads = {k: fred(s, start_d) for k, s in SPREADS.items()}
    except httpx.HTTPError:
        spreads = None  # FRED down: no shadow measure this run

    days = sorted(d for d in prices[agg] if d >= start and (until is None or d <= until))
    if len(days) < 2:
        return {"start": start, "days": len(days), "note": "Not enough trading days since the high-water-mark start yet.",
                "sheet_priced": sheet_priced}

    def holdings_on(date: str) -> list[dict]:
        i = bisect.bisect_right(snap_dates, date)
        return snaps[snap_dates[i - 1] if i else snap_dates[0]]  # before the first snapshot, assume its shares

    def meta(sym: str) -> dict:
        return securities.get(sym, {})

    def usable(p: dict) -> bool:
        """Mapped, with a duration, and not a broken sheet row; anything else counts as unmapped."""
        m = meta(p["symbol"])
        return bool(m) and m.get("duration") is not None and not p.get("error") and p["symbol"] not in no_price

    rel_w, fund_w, agg_w = [1.0], 1.0, 1.0
    rates_rel = [0.0]
    fund_curve, agg_curve = [1.0], [1.0]   # daily wealth, kept only for the dashboard's chart
    for prev, day in zip(days, days[1:]):
        hold = holdings_on(prev)
        mv = {p["symbol"]: p["market_value"] for p in hold if usable(p)}
        total = sum(mv.values())
        r_f = 0.0
        for sym, v in mv.items():
            p0, p1 = asof(prices[sym], prev), asof(prices[sym], day)
            if p0 and p1:
                r_f += v / total * (p1 / p0 - 1)
        r_a = prices[agg][day] / prices[agg][prev] - 1
        fund_w *= 1 + r_f
        agg_w *= 1 + r_a
        rel_w.append(fund_w / agg_w)
        fund_curve.append(fund_w)
        agg_curve.append(agg_w)

        y0 = {m: asof(yields[m], prev) for m in YIELDS}
        y1 = {m: asof(yields[m], day) for m in YIELDS}
        if None in y0.values() or None in y1.values():
            rates_rel.append(rates_rel[-1])
            continue
        fund_rates = -sum(v / total * meta(s)["duration"] * yield_change(meta(s)["duration"], y0, y1) / 100 for s, v in mv.items())
        agg_rates = -book["agg_duration"] * yield_change(book["agg_duration"], y0, y1) / 100
        rates_rel.append(rates_rel[-1] + fund_rates - agg_rates)

    # Losses measured from the relative-wealth high-water mark.
    peak_i = max(range(len(rel_w)), key=lambda i: rel_w[i])
    total_loss = (1 - rel_w[-1] / rel_w[peak_i]) * 100
    rates_loss = -(rates_rel[-1] - rates_rel[peak_i]) * 100
    credit_loss = total_loss - rates_loss

    # Shadow: spread duration x spread change since the mark (percentage points -> % of fund).
    hwm_day, today = days[peak_i], days[-1]
    hold = holdings_on(today)
    total_mv = sum(p["market_value"] for p in hold if usable(p))
    unmapped = [p for p in hold if not usable(p)]
    unmapped_share = sum(p["market_value"] for p in unmapped) / (total_mv + sum(p["market_value"] for p in unmapped))

    def d_spread(k):
        a, b = asof(spreads[k], hwm_day), asof(spreads[k], today)
        return (b - a) if a is not None and b is not None else 0.0
    shadow = None if spreads is None else _shadow([p for p in hold if usable(p)], meta, total_mv, d_spread, cfg)

    return {
        "start": start, "hwm_date": hwm_day, "as_of": today, "days": len(days),
        "fund_return": (fund_w - 1) * 100, "agg_return": (agg_w - 1) * 100,
        "total_loss": total_loss, "rates_loss": rates_loss, "credit_loss": credit_loss, "shadow": shadow,
        "spread_change_bp": {k: round(d_spread(k) * 100) for k in SPREADS} if spreads else None,
        "stages": stages(cfg, total_loss, rates_loss, credit_loss, shadow),
        "sectors": sector_levels(cfg, securities, hold, prices, snaps),
        "positions": position_levels(cfg, securities, hold, prices, snaps, peers),
        "sheet_priced": sheet_priced,
        "assumed_shares": start < snap_dates[0],
        "unmapped": [p["symbol"] for p in unmapped] if unmapped_share > UNMAPPED_WARN else [],
        "unmapped_share": unmapped_share,
        "trading_days": days,
        # Cumulative % since the start, one value per trading day. Nothing in the stop logic reads this.
        "series": {"fund": [(x - 1) * 100 for x in fund_curve], "agg": [(x - 1) * 100 for x in agg_curve],
                   "relative": [(x - 1) * 100 for x in rel_w], "rates_relative": [x * 100 for x in rates_rel]},
    }


def _shadow(hold, meta, total_mv, d_spread, cfg) -> float:
    """Spread duration x spread change since the mark: fund credit positions minus the Agg's credit share."""
    fund_shadow = 0.0
    for p in hold:
        m = meta(p["symbol"])
        hy = hy_fraction(m)
        if hy is None or m.get("duration") is None or p.get("error") or m.get("sleeve") in ("structured", "Structured Products"):
            continue
        move = d_spread("EM") if m.get("sleeve") in ("em", "EM") else (1 - hy) * d_spread("IG") + hy * d_spread("HY")
        fund_shadow += p["market_value"] / total_mv * m["duration"] * move
    agg_shadow = cfg["agg_credit_weight"] * cfg["agg_credit_spread_duration"] * d_spread("IG")
    return fund_shadow - agg_shadow


def _status(loss: float, levels: dict[str, float], warn: float) -> str:
    passed = [name for name, lvl in levels.items() if loss >= lvl]
    if passed:
        return passed[-1].upper()
    first_name, first = next(iter(levels.items()))
    return f"early warning ({first_name} at {first}%)" if loss >= warn * first else "ok"


def stages(cfg: dict, total: float, rates: float, credit: float, shadow: float) -> dict:
    w = cfg["early_warning"]
    out = {
        "rates": _status(rates, cfg["rates"], w),
        "credit": _status(credit, cfg["credit"], w),
        "fund": _status(total, cfg["fund"], w),
    }
    # Shadow can trigger the next credit stage's review (never its de-risk action).
    if shadow is None:
        out["shadow"] = "unavailable (FRED spreads unreachable)"
        return out
    nxt = next(((n, l) for n, l in cfg["credit"].items() if credit < l), None)
    out["shadow"] = (f"REVIEW of {nxt[0]} (shadow {shadow:.2f}% >= {nxt[1]}%)" if nxt and shadow >= nxt[1] else "ok")
    return out


def _return_since(series: dict[str, float], start: str, end: str) -> float | None:
    a, b = asof(series, start), asof(series, end)
    return (b / a - 1) * 100 if a and b else None


def sector_levels(cfg, securities, hold, prices, snaps) -> list[dict]:
    """Each team sleeve vs. an LQD/HYG blend matched to its IG/HY mix, since its first snapshot."""
    first_seen = {}
    for d in sorted(snaps):
        for p in snaps[d]:
            first_seen.setdefault(p["symbol"], d)
    out = []
    for sleeve, (l1, l2) in cfg["sector"].items():
        members = [p for p in hold if securities.get(p["symbol"], {}).get("sleeve") == sleeve]
        if not members:
            continue
        start = min(first_seen[p["symbol"]] for p in members)
        end = max(prices[cfg["agg_proxy"]])
        mv = sum(p["market_value"] for p in members)
        sleeve_ret = sum(p["market_value"] / mv * (_return_since(prices[p["symbol"]], start, end) or 0) for p in members)
        hy = sum(p["market_value"] * (hy_fraction(securities[p["symbol"]]) or 0) for p in members) / mv
        peer = (1 - hy) * (_return_since(prices[cfg["peers"]["IG"]], start, end) or 0) + hy * (_return_since(prices[cfg["peers"]["HY"]], start, end) or 0)
        loss = max(0.0, peer - sleeve_ret)
        out.append({"sleeve": sleeve, "loss_vs_peer": round(loss, 2), "L1": l1, "L2": l2,
                    "status": "L2 DE-RISK" if loss >= l2 else "L1 REVIEW" if loss >= l1 else "ok", "since": start})
    return out


def position_levels(cfg, securities, hold, prices, snaps, peers) -> list[dict]:
    """Single-name bonds vs. their IG or HY peer since first seen in the sheet."""
    first_seen = {}
    for d in sorted(snaps):
        for p in snaps[d]:
            first_seen.setdefault(p["symbol"], d)
    out = []
    for p in hold:
        m = securities.get(p["symbol"], {})
        if "issuer_ticker" not in m:
            continue
        start, end = first_seen[p["symbol"]], max(prices[cfg["agg_proxy"]])
        own = _return_since(prices[p["symbol"]], start, end)
        peer = _return_since(prices[peers[m["bucket"]]], start, end)
        if own is None or peer is None:
            continue
        loss = max(0.0, peer - own)
        review, stop = cfg["position"][m["bucket"]]
        out.append({"symbol": p["symbol"], "bucket": m["bucket"], "loss_vs_peer": round(loss, 2), "review": review, "stop": stop,
                    "status": "STOP" if loss >= stop else "REVIEW" if loss >= review else "ok", "since": start})
    return out


def report(r: dict) -> str:
    if "note" in r:
        return f"Stop-loss v3 (since {r['start']}): {r['note']}"
    warnings = []
    if r.get("unmapped"):
        warnings.append(f"  WARNING: {', '.join(r['unmapped'])} ({r['unmapped_share']:.1%} of the book) have no entry in book.json "
                     "and are left out; these figures don't cover the whole fund.")
    lines = [
        f"Stop-loss v3 status, {r['start']} to {r['as_of']} ({r['days']} trading days; high-water mark {r['hwm_date']})",
        f"  Fund {r['fund_return']:+.2f}% vs Agg (AGG) {r['agg_return']:+.2f}%",
        f"  Loss from high-water mark: total {r['total_loss']:.2f}% = rates {r['rates_loss']:+.2f}% + credit {r['credit_loss']:+.2f}%",
        (f"  Shadow (spread move since the mark): {r['shadow']:+.2f}%  [IG {r['spread_change_bp']['IG']:+d}bp, HY {r['spread_change_bp']['HY']:+d}bp, EM {r['spread_change_bp']['EM']:+d}bp]"
         if r["shadow"] is not None else "  Shadow: unavailable this run (FRED spreads unreachable); the stages below don't depend on it"),
        f"  Stages: rates {r['stages']['rates']}; credit {r['stages']['credit']}; fund {r['stages']['fund']}; shadow {r['stages']['shadow']}",
    ]
    lines += warnings
    lines.append("  Sector levels: " + ("; ".join(f"{s['sleeve']} {s['loss_vs_peer']}% vs L1 {s['L1']}% -> {s['status']}" for s in r["sectors"])
                                        if r["sectors"] else "no team sleeves held (ETF book)"))
    lines.append("  Position levels: " + ("; ".join(f"{p['symbol']} {p['loss_vs_peer']}% vs peer -> {p['status']}" for p in r["positions"])
                                          if r["positions"] else "no single-name bonds held"))
    if r["assumed_shares"]:
        lines.append("  Note: dates before the first snapshot use that snapshot's shares (a back-test, not the actual history).")
    if r["sheet_priced"]:
        lines.append(f"  Note: priced from the sheet (price only, no accrued): {', '.join(r['sheet_priced'])}.")
    lines.append("  Approximate: durations come from the holdings sheet; rates use a duration-matched point on the curve, not full key rates.")
    return "\n".join(lines)


def triggered(r: dict, cfg: dict) -> dict[str, dict]:
    """Every level currently passed, keyed by item, with its stage rank (1 = first level)."""
    out = {}
    for budget, loss in (("rates", r["rates_loss"]), ("credit", r["credit_loss"]), ("fund", r["total_loss"])):
        levels = list(cfg[budget].items())
        rank = sum(loss >= lvl for _, lvl in levels)
        if rank:
            name, lvl = levels[rank - 1]
            out[budget] = {"rank": rank, "label": f"{budget.capitalize()} budget: {name}", "reading": loss,
                           "level": lvl, "action": ACTIONS[budget][rank - 1]}
    if r["shadow"] is not None and r["stages"]["shadow"] != "ok":
        out["shadow"] = {"rank": 1, "label": "Shadow measure: " + r["stages"]["shadow"], "reading": r["shadow"],
                         "level": None, "action": ACTIONS["shadow"][0]}
    for sct in r["sectors"]:
        rank = (sct["loss_vs_peer"] >= sct["L1"]) + (sct["loss_vs_peer"] >= sct["L2"])
        if rank:
            out[f"sector:{sct['sleeve']}"] = {"rank": rank, "label": f"{sct['sleeve']} sleeve: {sct['status']}",
                                              "reading": sct["loss_vs_peer"], "level": [sct["L1"], sct["L2"]][rank - 1],
                                              "action": ACTIONS["sector"][rank - 1]}
    for pos in r["positions"]:
        rank = (pos["loss_vs_peer"] >= pos["review"]) + (pos["loss_vs_peer"] >= pos["stop"])
        if rank:
            out[f"position:{pos['symbol']}"] = {"rank": rank, "label": f"{pos['symbol']} ({pos['bucket']}): {pos['status']}",
                                                "reading": pos["loss_vs_peer"], "level": [pos["review"], pos["stop"]][rank - 1],
                                                "action": ACTIONS["position"][rank - 1]}
    return out


def _email_body(r: dict, new: dict[str, dict]) -> str:
    lines = [f"Stop-loss v3 triggered at the close of {r['as_of']}", ""]
    for item in new.values():
        level = f" (level {item['level']}%)" if item["level"] is not None else ""
        lines += [f"- {item['label']}: {item['reading']:.2f}%{level}", f"  Action: {item['action']}"]
    lines += ["", "Full status:", report(r), "",
              "Losses are relative to the Agg (AGG ETF) since the high-water mark; figures are approximate.",
              "Stage actions follow stop-loss v3: pre-approved stages need faculty sign-off before the trader executes."]
    return "\n".join(lines)


def notify_triggers(r: dict, send: bool, since: str | None = None) -> None:
    if "note" in r:
        print(f"Notify: {r['note']}")
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else {"last_friday": None, "ranks": {}}
    fridays = [d for d in r["trading_days"] if dt.date.fromisoformat(d).weekday() == 4]
    if not fridays:
        print("Notify: no Friday close since the high-water-mark start yet.")
        return
    pending = [f for f in fridays if not state["last_friday"] or f > state["last_friday"]]
    if not pending:
        print(f"Notify: Friday {fridays[-1]} already evaluated; next evaluation after the next Friday close.")
        return
    # Evaluate every missed Friday in order, so none is skipped; stop at the first one that can't be done yet.
    for friday in pending:
        if not _evaluate_friday(r, friday, state, send, since):
            return
        state = json.loads(STATE.read_text())


def _alert_once(friday: str, message: str) -> None:
    """Desktop notification the first time a given Friday is held, so a hold is never only in the log."""
    state = json.loads(STATE.read_text()) if STATE.exists() else {"last_friday": None, "ranks": {}}
    if state.get("held_alerted") == friday:
        return
    sync_book._notify_mac("MPSIF FI: stop-loss check on hold", message)
    state["held_alerted"] = friday
    STATE.write_text(json.dumps(state, indent=1))


def _evaluate_friday(r: dict, friday: str, state: dict, send: bool, since: str | None) -> bool:
    """Evaluate one Friday close. Returns True once that Friday is recorded as evaluated."""
    # Prices for today can be intraday; wait until well after the 4 pm close in New York.
    now_ny = dt.datetime.now(ZoneInfo("America/New_York"))
    if friday == now_ny.date().isoformat() and now_ny.hour < 18:
        print(f"Notify: Friday {friday} is today; evaluating after 6 pm New York time, once closing prices are final.")
        return False
    # The rates/credit split needs that Friday's yields (the Treasury publishes them the same evening).
    if max(treasury_yields(dt.date.fromisoformat(friday))[10]) < friday:
        print(f"Notify: waiting for the Treasury's yields for Friday {friday}; will evaluate on the next run.")
        return False
    if r["as_of"] != friday:
        r = run(since, until=friday)
    if r.get("unmapped"):
        # Never record a Friday as checked on a partial book; it is evaluated once every holding can be measured.
        msg = (f"Friday {friday} stop-loss check is on hold: {', '.join(r['unmapped'])} ({r['unmapped_share']:.1%} of the book) "
               "can't be measured (no classification, duration or price).")
        print(f"Notify: {msg}")
        _alert_once(friday, msg)
        return False

    cfg = json.loads(BOOK.read_text())["stoploss"]
    now = triggered(r, cfg)
    new = {k: v for k, v in now.items() if v["rank"] > state["ranks"].get(k, 0)}
    if new:
        subject = f"[MPSIF FI] Stop-loss triggered ({r['as_of']}): " + "; ".join(v["label"] for v in new.values())
        body = _email_body(r, new)
        msgs = []
        for addr in notify.all_recipients():  # one email each, so nobody sees the others' addresses
            m = EmailMessage()
            m["Subject"], m["To"] = subject[:240], addr
            m["From"] = os.environ.get("MAIL_FROM", "mpsif-fi-monitor@localhost")
            m.set_content(body)
            msgs.append(m)
        sent = notify.deliver(msgs, send, "stoploss")
        if len(sent) != len(msgs):
            return False  # outbox only or partial send: leave the state so the next run tries again
    else:
        print(f"Notify: no new stop-loss levels passed at the close of {r['as_of']}.")
    STATE.write_text(json.dumps({"last_friday": friday, "ranks": {k: v["rank"] for k, v in now.items()}}, indent=1))
    return True

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="start date (YYYY-MM-DD) instead of hwm_start in book.json")
    ap.add_argument("--notify", action="store_true", help="email levels newly passed at the Friday close")
    ap.add_argument("--send", action="store_true", help="with --notify: send instead of writing to the outbox")
    args = ap.parse_args()
    try:
        if args.notify:
            # Pick up new holdings (and classify them) before judging a Friday; this job has the Jev key.
            import sync_book
            sync_book.sync()
        result = run(args.since)
        print(report(result))
        if args.notify:
            notify_triggers(result, args.send, args.since)
    except httpx.HTTPError as e:
        # One line in the log instead of a traceback; the next scheduled run tries again.
        print(f"[{dt.datetime.now().isoformat(timespec='seconds')}] Data source unreachable after retries ({type(e).__name__}: {e}); nothing evaluated.")
        sys.exit(1)
