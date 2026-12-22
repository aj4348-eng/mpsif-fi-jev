"""Build the Investment Committee dashboard: one self-contained HTML page.

    python dashboard/build.py --out site/index.html           encrypted with DASHBOARD_PASSPHRASE
    python dashboard/build.py --out preview.html --plain      plain copy, for a local look only

Everything on the page comes from files already kept by this project:
  book.json and reports/snapshots/    positions, sleeves, HY share, duration, trades first seen
  loss_tracker.run()                  fund against the Agg since the stop-loss start, and every stop level
  dashboard/feed/views.csv            the Duration Tracker's list of duration views (copied in by hand for now)
The build never syncs the sheet, never notifies and never writes outside --out.
The page is published where anyone can fetch it, so the whole page (data, layout and code)
is encrypted with AES-256-GCM under a key derived from the passphrase (PBKDF2, 1,000,000 rounds).
"""
import argparse
import base64
import csv
import datetime as dt
import json
import os
import statistics
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import loss_tracker  # noqa: E402
from sync_book import hy_fraction  # noqa: E402

NY = ZoneInfo("America/New_York")
PBKDF2_ROUNDS = 1_000_000   # slow on purpose: the passphrase is short, so each guess must cost something
MIN_PASSPHRASE = 8
# Single-name bonds carry their team sleeve; targets are set per asset class (same map as book.py).
GROUP = {"Energy": "us_corporate", "Healthcare": "us_corporate", "Consumer / Retail": "us_corporate",
         "Financials": "us_corporate", "Media & Technology": "us_corporate",
         "EM": "em", "Structured Products": "structured"}
GROUP_NAME = {"treasuries": "Treasuries", "mbs": "MBS", "us_corporate": "Corporate", "em": "EM",
              "structured": "Structured", "cash": "Cash"}
SHOCKS = [-100, -50, -25, 25, 50, 100]
STALE_DAYS = 7


def _holdings_date(text):
    """'Dec 10, 2026 4:51 PM ET' -> date, or None."""
    try:
        return dt.datetime.strptime(" ".join(text.split()[:3]), "%b %d, %Y").date()
    except Exception:
        return None


def positions(book):
    pos = book["positions"]
    total = sum(p["market_value"] for p in pos)
    rows = []
    for p in pos:
        group = GROUP.get(p["sleeve"], p["sleeve"])
        bond = "issuer_ticker" in p
        rows.append({
            "name": "Unsettled cash (pending activity)" if p["symbol"].startswith("PENDING") else p.get("name") or p["symbol"],
            "id": p["symbol"], "ticker": p.get("issuer_ticker") or p["symbol"],
            "bond": bond, "group": group, "group_name": GROUP_NAME.get(group, group.title()),
            "team": p["sleeve"] if p["sleeve"] in GROUP else None,
            "bucket": p["bucket"], "hy_share": p.get("hy_share") if p["bucket"] == "MIXED" else None,
            "mv": p["market_value"], "weight": p["market_value"] / total * 100,
            "duration": p["duration"], "dur_contrib": p["duration"] * p["market_value"] / total,
        })
    return rows, total


def sleeves(book, rows):
    out = []
    for key, target in book["targets"].items():
        w = sum(r["weight"] for r in rows if r["group"] == key)
        out.append({"key": key, "name": GROUP_NAME.get(key, key), "actual": w, "target": target * 100, "gap": w - target * 100,
                    "dur_contrib": sum(r["dur_contrib"] for r in rows if r["group"] == key)})
    for key in sorted({r["group"] for r in rows} - set(book["targets"])):
        out.append({"key": key, "name": GROUP_NAME.get(key, key), "actual": sum(r["weight"] for r in rows if r["group"] == key),
                    "target": None, "gap": None, "dur_contrib": sum(r["dur_contrib"] for r in rows if r["group"] == key)})
    teams = []
    corp = [r for r in rows if r["group"] == "us_corporate"]
    for team in sorted({r["team"] for r in corp if r["team"]}):
        members = [r for r in corp if r["team"] == team]
        teams.append({"name": team, "weight": sum(r["weight"] for r in members), "bonds": len(members),
                      "hy": sum(r["weight"] for r in members if r["bucket"] == "HY")})
    etf = [r for r in corp if not r["team"]]
    if etf:
        teams.append({"name": "Still in HYG and LQD", "weight": sum(r["weight"] for r in etf), "bonds": 0,
                      "hy": sum(r["weight"] for r in etf if r["bucket"] == "HY")})
    return out, teams


def credit(book):
    pos = [p for p in book["positions"] if hy_fraction(p) is not None]
    mv = sum(p["market_value"] for p in pos)
    hy = sum(p["market_value"] * hy_fraction(p) for p in pos) / mv
    lo, hi = book["hy_share_band"]
    hlo, hhi = book["hy_share_hard"]
    status = "inside the band" if lo <= hy <= hi else "outside the soft band" if hlo <= hy <= hhi else "past the hard limit"
    return {"hy_share": hy * 100, "target": book["hy_share_target"] * 100, "band": [lo * 100, hi * 100], "hard": [hlo * 100, hhi * 100],
            "status": status, "level": "ok" if lo <= hy <= hi else "warn" if hlo <= hy <= hhi else "bad",
            "estimated": [p["symbol"] for p in pos if p.get("hy_share_estimated")]}


def rates(book, rows, nav, views):
    d_book, d_agg = sum(r["dur_contrib"] for r in rows), book["agg_duration"]
    gap = d_book - d_agg
    live = next((v for v in views if v["status"] == "live"), None)
    proposed = next((v for v in reversed(views) if v["status"] == "proposed"), None)
    return {
        "book": d_book, "agg": d_agg, "gap": gap,
        "live": live and {"id": live["id"], "target": live["target"]},
        "proposed": proposed and {"id": proposed["id"], "target": proposed["target"]},
        "dv01": nav * d_book / 10000, "dv01_agg": nav * d_agg / 10000, "dv01_active": nav * gap / 10000,
        "shocks": [{"bp": s, "fund": -d_book * s / 100, "agg": -d_agg * s / 100, "relative": -gap * s / 100,
                    "relative_usd": -gap * s / 100 / 100 * nav} for s in SHOCKS],
    }


def stops(book, r, names):
    cfg = book["stoploss"]
    budgets = []
    for key, label, loss in (("rates", "Rates", r["rates_loss"]), ("credit", "Credit", r["credit_loss"]), ("fund", "Whole fund", r["total_loss"])):
        levels = [{"name": n, "level": l} for n, l in cfg[key].items()]
        nxt = next((l for l in levels if loss < l["level"]), None)
        status = r["stages"][key]
        budgets.append({"key": key, "name": label, "loss": loss, "levels": levels, "status": status,
                        "level": "ok" if status == "ok" else "warn" if status.startswith("early warning") else "bad",
                        "to_next": nxt and nxt["level"] - loss, "next": nxt and nxt["name"]})
    return {
        "as_of": r["as_of"], "start": r["start"], "hwm_date": r["hwm_date"], "days": r["days"],
        "early_warning": cfg["early_warning"], "budgets": budgets,
        "shadow": r["shadow"], "shadow_status": r["stages"].get("shadow"), "spread_change_bp": r["spread_change_bp"],
        "sectors": [{"name": s["sleeve"], "loss": s["loss_vs_peer"], "l1": s["L1"], "l2": s["L2"], "status": s["status"], "since": s["since"]}
                    for s in r["sectors"]],
        "positions": [{"name": names.get(p["symbol"], p["symbol"]), "id": p["symbol"], "bucket": p["bucket"], "loss": p["loss_vs_peer"],
                       "l1": p["review"], "l2": p["stop"], "status": p["status"], "since": p["since"]} for p in r["positions"]],
        "left_out": r["unmapped"], "left_out_share": r["unmapped_share"] * 100,
        # Sleeves the policy sets a level for and the fund holds, but only through funds the tracker has no peer for.
        "not_measured": [name for name in cfg["sector"] if name not in {s["sleeve"] for s in r["sectors"]}
                         and any(GROUP.get(name) == GROUP.get(p["sleeve"], p["sleeve"]) for p in book["positions"])],
    }


def performance(r):
    s, days = r["series"], r["trading_days"]
    rel = [1 + x / 100 for x in s["relative"]]
    daily = [(b / a - 1) * 100 for a, b in zip(rel, rel[1:])]
    te = statistics.stdev(daily) * 252 ** 0.5 if len(daily) > 2 else None
    def window(n):
        if len(days) <= n:
            return None
        f = lambda xs: ((1 + xs[-1] / 100) / (1 + xs[-1 - n] / 100) - 1) * 100
        return {"from": days[-1 - n], "fund": f(s["fund"]), "agg": f(s["agg"]), "relative": f(s["relative"])}
    return {"days": days, "fund": s["fund"], "agg": s["agg"], "relative": s["relative"], "rates_relative": s["rates_relative"],
            "week": window(5), "month": window(21),
            "start": r["start"], "as_of": r["as_of"], "fund_return": r["fund_return"], "agg_return": r["agg_return"],
            "relative_return": s["relative"][-1], "rates_part": s["rates_relative"][-1],
            "credit_part": s["relative"][-1] - s["rates_relative"][-1], "tracking_error": te}


def trades(book, names):
    """Share changes between consecutive daily snapshots: when a trade first showed in the book, not its trade date."""
    snaps = loss_tracker.snapshots()
    sec = book["securities"]
    out, prev = [], None
    for date in sorted(snaps):
        now = {p["symbol"]: p for p in snaps[date]}
        if prev is not None:
            for sym in sorted(set(now) | set(prev)):
                if sec.get(sym, {}).get("bucket") == "CASH" or "PENDING" in sym:
                    continue
                a, b = prev.get(sym, {}).get("shares") or 0.0, now.get(sym, {}).get("shares") or 0.0
                ref = now.get(sym) or prev.get(sym)
                price = ref.get("price") or (ref["market_value"] / ref["shares"] if ref.get("shares") else 0)
                usd = abs(b - a) * price
                if abs(b - a) > 0.5 and usd >= 500:   # skips reinvested dividends and rounding
                    out.append({"date": date, "side": "Bought" if b > a else "Sold", "name": names.get(sym, sym), "id": sym,
                                "bond": "issuer_ticker" in sec.get(sym, {}), "usd": usd})
        prev = now
    return out[::-1]


def views_feed(agg_duration):
    path = HERE / "feed" / "views.csv"
    if not path.exists():
        return []
    label = {"live": "Live target", "proposed": "Proposed, not voted", "superseded": "Superseded, never adopted", "closed": "Closed"}
    out = []
    for row in csv.DictReader(path.open()):
        try:
            target = agg_duration + float(row["dtotal"])
        except (ValueError, KeyError):
            target = None
        out.append({"id": row["id"], "title": row["title"], "status": row["status"], "status_label": label.get(row["status"], row["status"]),
                    "issued": row["issued"], "opened": row.get("opened") or None, "closed": row.get("closed") or None, "target": target})
    return out


def duration_history(book):
    """Book duration on each snapshot day. Early snapshots carry no durations, so today's figure per holding stands in."""
    sec, out = book["securities"], []
    snaps = loss_tracker.snapshots()
    for date in sorted(snaps):
        mv = dur = 0.0
        for p in snaps[date]:
            d = p.get("duration")
            if d is None or not 0 <= d <= 40:      # missing, or a typo in the sheet that day
                d = sec.get(p["symbol"], {}).get("duration")
            if d is None:
                continue
            mv += p["market_value"]
            dur += p["market_value"] * d
        if mv:
            out.append({"date": date, "duration": dur / mv})
    return out


def _changes(series, scale=1.0):
    keys = sorted(series)
    if not keys:
        return None
    last = keys[-1]
    back = lambda n: series[keys[max(0, len(keys) - 1 - n)]]
    return {"as_of": last, "level": series[last], "d1w": (series[last] - back(5)) * scale, "d1m": (series[last] - back(21)) * scale}


def market(problems):
    out = {"yields": [], "spreads": []}
    start = dt.date.today() - dt.timedelta(days=75)
    try:
        y = loss_tracker.treasury_yields(start)
        for m in sorted(y):
            c = _changes(y[m], 100)
            if c:
                out["yields"].append({"name": f"{m}y", **c})
        days = sorted(set(y[2]) & set(y[10]))
        c = _changes({d: (y[10][d] - y[2][d]) * 100 for d in days})
        if c:
            out["yields"].append({"name": "2s10s", "bp": True, **c})
    except Exception as e:
        problems.append(f"Treasury yields unavailable ({type(e).__name__})")
    try:
        label = {"IG": "IG corporate OAS", "HY": "HY corporate OAS", "EM": "EM corporate OAS"}
        for k, sid in loss_tracker.SPREADS.items():
            c = _changes({d: v * 100 for d, v in loss_tracker.fred(sid, start).items()})
            if c:
                out["spreads"].append({"name": label.get(k, k), **c})
    except Exception as e:
        problems.append(f"Credit spreads unavailable ({type(e).__name__})")
    return out


def calendar():
    today, out = dt.datetime.now(NY).date().isoformat(), []
    path = ROOT / "fomc_dates.txt"
    if path.exists():
        for line in path.read_text().splitlines():
            if line[:4].isdigit() and line[:10] >= today:
                out.append({"date": line[:10], "event": "FOMC statement, 2:00 PM ET", "note": line[10:].strip()})
    return out[:3]


def alerts(d):
    out = []
    add = lambda level, text: out.append({"level": level, "text": text})
    m = d["meta"]
    if m["age_days"] is not None and m["age_days"] > STALE_DAYS:
        add("warn", f"Positions are {m['age_days']} days old (as of {m['holdings_as_of']}). Trades since then are not on this page.")
    sp = d.get("stale_prices")
    if sp:
        add("warn", f"{sp['count']} single-name bonds ({sp['share']:.0f}% of the fund) are still priced as of the sheet's date, so they show no "
                    f"return since then. Recent performance and the bond stop-loss rows are behind the market until the sheet is updated.")
    st = d.get("stops")
    if st:
        for b in st["budgets"]:
            if b["level"] != "ok":
                add(b["level"], f"{b['name']} stop-loss budget: {b['status']} (loss {b['loss']:.2f}%).")
        if st["shadow_status"] and st["shadow_status"] not in ("ok",) and not st["shadow_status"].startswith("unavailable"):
            add("warn", f"Credit shadow measure: {st['shadow_status']}.")
        for s in st["sectors"]:
            if s["status"] != "ok":
                add("warn" if s["status"].startswith("early") else "bad", f"{s['name']} sleeve: {s['status']} ({s['loss']:.2f}% behind its peer).")
        for p in st["positions"]:
            if p["status"] != "ok":
                add("warn" if p["status"].startswith("early") else "bad", f"{p['name']}: {p['status']} ({p['loss']:.2f}% behind its peer).")
        if st["not_measured"]:
            add("info", f"{' and '.join(st['not_measured'])} sleeve levels are in the stop-loss policy but are not measured here yet.")
        if st["left_out"]:
            add("warn", f"{len(st['left_out'])} holdings ({st['left_out_share']:.1f}% of the fund) cannot be measured and are left out of the stops.")
    c = d["credit"]
    if c["level"] != "ok":
        add("bad" if c["level"] == "bad" else "warn", f"High yield is {c['hy_share']:.1f}% of credit, {c['status']} ({c['band'][0]:.0f} to {c['band'][1]:.0f}%).")
    for s in d["sleeves"]:
        if s["gap"] is not None and abs(s["gap"]) >= 3:
            add("info", f"{s['name']} is {abs(s['gap']):.1f} points {'under' if s['gap'] < 0 else 'over'} its {s['target']:.0f}% target.")
    r = d["rates"]
    if r["live"] and abs(r["book"] - r["live"]["target"]) >= 0.5:
        add("info", f"Book duration is {r['book']:.2f}y against the live {r['live']['target']:.1f}y target ({r['live']['id']}).")
    if r["proposed"]:
        add("info", f"{r['proposed']['id']} proposes a {r['proposed']['target']:.1f}y target. It is not voted and not in the book.")
    for p in d["problems"]:
        add("warn", p + ".")
    return out


def collect():
    book = json.loads(loss_tracker.BOOK.read_text())
    problems = []
    rows, nav = positions(book)
    names = {r["id"]: r["name"] for r in rows}
    names.update({s: m.get("name", s) for s, m in book["securities"].items() if s not in names})
    held = _holdings_date(book.get("holdings_as_of") or "")
    now = dt.datetime.now(NY)
    d = {"meta": {"built_at": now.strftime("%b %-d, %Y %-I:%M %p ET"), "holdings_as_of": book.get("holdings_as_of"),
                  "age_days": (now.date() - held).days if held else None, "synced_at": book.get("synced_at"),
                  "nav": nav, "count": len(rows), "bonds": sum(r["bond"] for r in rows)},
         "positions": rows, "problems": problems, "stale_prices": None}
    d["sleeves"], d["teams"] = sleeves(book, rows)
    d["credit"] = credit(book)
    d["views"] = views_feed(book["agg_duration"])
    d["rates"] = rates(book, rows, nav, d["views"])
    try:
        r = loss_tracker.run()
        if "series" not in r:
            raise RuntimeError(r.get("note", "no result"))
        d["stops"] = stops(book, r, names)
        d["performance"] = performance(r)
        priced = set(r["sheet_priced"])
        share = sum(x["weight"] for x in rows if x["id"] in priced)
        if priced and held and r["as_of"] > held.isoformat():
            d["stale_prices"] = {"count": len(priced), "share": share, "since": held.isoformat(), "through": r["as_of"]}
    except Exception as e:
        d["stops"] = d["performance"] = None
        problems.append(f"Stop-loss and performance figures unavailable ({type(e).__name__}: {str(e)[:80]})")
    try:
        d["trades"] = trades(book, names)
    except Exception as e:
        d["trades"] = []
        problems.append(f"Trades unavailable ({type(e).__name__})")
    try:
        d["duration_history"] = duration_history(book)
    except Exception as e:
        d["duration_history"] = []
        problems.append(f"Duration history unavailable ({type(e).__name__})")
    d["market"] = market(problems)
    d["calendar"] = calendar()
    d["alerts"] = alerts(d)
    return d


def render(data):
    page = (HERE / "template.html").read_text()
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    assert page.count("/*__DATA__*/null") == 1
    return page.replace("/*__DATA__*/null", blob)


def encrypt(html, passphrase):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ROUNDS).derive(passphrase.encode())
    ct = AESGCM(key).encrypt(iv, html.encode(), None)
    b64 = lambda b: base64.b64encode(b).decode()
    box = json.dumps({"v": 1, "rounds": PBKDF2_ROUNDS, "salt": b64(salt), "iv": b64(iv), "ct": b64(ct)})
    lock = (HERE / "lock.html").read_text()
    assert lock.count("/*__BOX__*/null") == 1
    return lock.replace("/*__BOX__*/null", box)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--plain", action="store_true", help="no encryption: a local preview, never for publishing")
    ap.add_argument("--data", help="also write the page's data as JSON here (plain; local checks only)")
    ap.add_argument("--strict", action="store_true", help="write nothing if the stop-loss figures could not be computed")
    args = ap.parse_args()
    data = collect()
    if args.strict and not data.get("stops"):
        sys.exit(f"Stop-loss figures unavailable, so the last published page is kept: {data['problems']}")
    html = render(data)
    if args.data:
        Path(args.data).write_text(json.dumps(data, indent=1))
    if not args.plain:
        passphrase = os.environ.get("DASHBOARD_PASSPHRASE", "").strip()   # the lock page trims what the reader types
        if len(passphrase) < MIN_PASSPHRASE:
            sys.exit(f"DASHBOARD_PASSPHRASE is missing or shorter than {MIN_PASSPHRASE} characters; nothing was written.")
        html = encrypt(html, passphrase)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print(f"Dashboard written to {out} ({'plain preview' if args.plain else 'encrypted'}, {len(html):,} bytes); "
          f"{len(data['alerts'])} items need attention; problems: {data['problems'] or 'none'}")


if __name__ == "__main__":
    main()
