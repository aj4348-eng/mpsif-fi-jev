"""Update book.json from the fund's holdings Google Sheet.

The job is simple: track what the fund holds. Everything is read from one tab, "Tracker".

- The tab is found by its name, so rebuilding it (which changes its ID) or reordering tabs
  doesn't matter. The last ID that worked is remembered as a fallback.
- Columns are found by their headers: Symbol, Shares, Price, Market value, Avg cost and
  Duration (yrs). Their order, and anything else on the tab, doesn't matter.
- A holding is a row with a symbol, a number of shares and a price or value. Section
  headings (MBS, Healthcare, "other...") have no shares, so they are skipped.
- "Pending activity" is the one row counted without shares: its value is unsettled cash,
  and the sheet's total includes it.
- A fund listed under several sectors (HYG and LQD under each corporate sleeve) is one
  holding: its rows are added up, and checked against the "HYG shares held" cell.
- The holdings must add up to the "Total portfolio" cell, or the last good book is kept.

What the sheet doesn't say (sleeve, IG/HY bucket, issuer ticker, kill criteria) lives in
book.json under `securities`. A new holding is classified automatically (classify.py: rules for
cash, Jev for everything else) and stored with `"auto": true`. A single-name bond needs its
`securities` entry written by hand, because the sheet has no description to classify it from.
A holding is held out of the checks only if it can't be measured at all; that raises a macOS
notification the first time.

book.py, monitor.py and the stop-loss job call sync() before they run, and a background job runs
it every 6 hours. If the sheet can't be read they keep using the last synced book, and after three
failures in a row a macOS notification says so.
"""

import csv
import datetime as dt
import io
import json
import os
import re
import subprocess
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).parent
BOOK = ROOT / "book.json"
SNAPSHOTS = ROOT / "reports" / "snapshots"  # one file per day: the loss tracker's history
STATE = ROOT / "reports" / "sync_state.json"  # the tab ID that last worked, and failures in a row
SHEET_ID = "1ceKxjvUTZ4CEzPDdwcROR7w-OCEuZvRrR9eBK4uiqg0"
SHEET_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}"
TAB_NAME = "Tracker"           # the one tab the sync reads; found by this name
RECONCILE_TOLERANCE = 0.001    # holdings must add up to the sheet's Total portfolio within 0.1%
SHARES_TOLERANCE = 0.01        # shares: split rows against the typed "shares held" cell
FAILURES_BEFORE_ALERT = 3      # failed syncs in a row before a desktop notification
# Header names, lower case. The first header that matches wins for each column.
COLUMNS = {
    "symbol": ("symbol", "ticker"),
    "shares": ("shares", "quantity"),
    "price": ("price", "last price ($)", "last price"),
    "market_value": ("market value", "current value ($)", "current value"),
    "avg_cost": ("avg cost", "avg cost basis ($)", "average cost"),
    "duration": ("duration (yrs)", "dur (yrs)", "duration"),
}


def _money(s: str) -> float | None:
    """Parse a number from a sheet cell; None for blanks, dashes and error cells (#N/A, #REF!, Loading...)."""
    s = s.strip().replace("$", "").replace(",", "").replace("+", "").replace("%", "")
    if not s:
        return None
    neg = s.startswith("-") or s.startswith("(")
    try:
        v = float(s.strip("-()"))
    except ValueError:
        return None
    return -v if neg else v


def _fetch_csv(gid: str, tries: int = 3) -> list[list[str]]:
    """Download one tab as CSV rows, retrying with backoff (the background job can run as the Mac wakes)."""
    url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export"
    for attempt in range(tries):
        try:
            resp = httpx.get(url, params={"format": "csv", "gid": gid}, timeout=30, follow_redirects=True)
            resp.raise_for_status()
            if "text/csv" not in resp.headers.get("content-type", ""):
                raise RuntimeError("sheet did not return CSV (is it still shared by link?)")
            return list(csv.reader(io.StringIO(resp.text)))
        except httpx.HTTPError:
            if attempt == tries - 1:
                raise
            time.sleep(10 * (attempt + 1))


class SheetLayoutError(RuntimeError):
    """The sheet doesn't look the way the sync expects; the last good book is kept."""


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=1))
    os.replace(tmp, STATE)


def _tabs() -> dict[str, str]:
    """{tab name: gid} for every tab, from the sheet's read-only web view."""
    resp = httpx.get(f"{SHEET_URL}/htmlview", timeout=30, follow_redirects=True)
    resp.raise_for_status()
    found = re.findall(r'name:\s*"((?:[^"\\]|\\.)*)"[^{}]*?gid:\s*"(\d+)"', resp.text)
    return {bytes(name, "utf-8").decode("unicode_escape"): gid for name, gid in found}


def _find_tab(state: dict) -> tuple[str, str]:
    """(gid, how it was found) for the Tracker tab. Never guesses another tab: the sheet
    keeps old copies of the holdings on other tabs, and reading one would be worse than failing."""
    try:
        tabs = _tabs()
    except httpx.HTTPError:
        tabs = {}
    if tabs:
        exact = [g for n, g in tabs.items() if n.strip().lower() == TAB_NAME.lower()]
        close = [g for n, g in tabs.items() if n.strip().lower().startswith(TAB_NAME.lower())]
        if len(exact) == 1 or (not exact and len(close) == 1):
            return (exact or close)[0], "by name"
        raise SheetLayoutError(f'no single tab named "{TAB_NAME}" (tabs: {", ".join(tabs) or "none"})')
    if state.get("tab_gid"):
        return state["tab_gid"], "by the last ID that worked (tab list not readable)"
    raise SheetLayoutError("could not list the sheet's tabs, and no earlier tab ID is on file")


def _columns(rows: list[list[str]]) -> tuple[int, dict[str, int]]:
    """(header row index, {field: column}) for the holdings table."""
    for i, r in enumerate(rows[:20]):
        cells = [c.strip().lower() for c in r]
        col = {}
        for field, names in COLUMNS.items():
            hit = next((cells.index(n) for n in names if n in cells), None)
            if hit is not None:
                col[field] = hit
        if "symbol" in col and "shares" in col and ("price" in col or "market_value" in col):
            return i, col
    raise SheetLayoutError("no header row with Symbol, Shares and Price or Market value")


def _labelled(rows: list[list[str]]) -> dict[str, str]:
    """Summary cells: {label in lower case: the next filled cell to its right}."""
    out = {}
    for r in rows:
        for i, c in enumerate(r):
            label = c.strip().lower()
            if label and (label in ("total portfolio", "positions as of") or label.endswith(" shares held")):
                value = next((v.strip() for v in r[i + 1:] if v.strip()), "")
                if value:
                    out.setdefault(label, value)
    return out


def parse_tab(rows: list[list[str]]) -> tuple[list[dict], str | None, list[str]]:
    """Holdings from the Tracker tab's rows: (one row per symbol, positions-as-of text, warnings).

    Raises SheetLayoutError if there is no holdings table or it doesn't add up to the tab's total.
    """
    h, col = _columns(rows)
    cell = lambda r, f: _money(r[col[f]]) if f in col and len(r) > col[f] else None
    merged, section = {}, None
    for r in rows[h + 1:]:
        name = r[col["symbol"]].strip() if len(r) > col["symbol"] else ""
        if not name:
            continue
        shares, price, value = cell(r, "shares"), cell(r, "price"), cell(r, "market_value")
        if shares is None:
            if name.upper().startswith("PENDING") and value:
                # Unsettled cash: a value with no shares. The sheet's Total portfolio counts it, so the book must too,
                # or a large pending amount fails the check below and freezes the book (Dec 2 to 10, 2026).
                merged[name.upper()] = {"symbol": name.upper(), "shares": value, "market_value": value, "cost": 0.0,
                                        "sections": [], "price": 1.0, "duration": 0.0}
            elif not name.endswith("..."):   # a section heading; "other..." rows are placeholders
                section = name
            continue
        sym = name.upper()
        if sym == "TOTAL":
            continue
        row = merged.setdefault(sym, {"symbol": sym, "shares": 0.0, "market_value": 0.0, "cost": 0.0, "sections": []})
        if price is None and value is None:
            row["error"] = "no price or value in the sheet"
        row["shares"] += shares
        row["market_value"] += value if value is not None else shares * (price or 0.0)
        avg = cell(r, "avg_cost")
        row["cost"] += shares * avg if avg is not None else 0.0
        # Price and duration are the same on every row of a symbol; the first number wins.
        if price is not None and "price" not in row:
            row["price"] = price
        dur = cell(r, "duration")
        if dur is not None and "duration" not in row:
            row["duration"] = dur
        if section and section not in row["sections"]:
            row["sections"].append(section)
    if not merged:
        raise SheetLayoutError("no holdings found on the Tracker tab")

    labels, warnings = _labelled(rows), []
    for sym, row in merged.items():
        typed = _money(labels.get(f"{sym.lower()} shares held", ""))
        if typed is not None and abs(typed - row["shares"]) > SHARES_TOLERANCE:
            # The typed cell is the input; the split rows are calculated from it.
            warnings.append(f"{sym}: rows add up to {row['shares']:g} shares but the sheet's total says {typed:g}; using {typed:g}")
            if row["shares"]:
                row["market_value"] *= typed / row["shares"]
                row["cost"] *= typed / row["shares"]
            row["shares"] = typed

    out = []
    for row in merged.values():
        cost = row.pop("cost")
        row["shares"] = round(row["shares"], 4)
        row["market_value"] = round(row["market_value"], 2)
        row["avg_cost"] = round(cost / row["shares"], 4) if cost and row["shares"] else None
        row.setdefault("price", round(row["market_value"] / row["shares"], 4) if row["shares"] else None)
        row["description"] = f"Listed under {', '.join(row['sections'])} in the holdings sheet" if row["sections"] else ""
        out.append(row)

    total = _money(labels.get("total portfolio", ""))
    parsed = sum(x["market_value"] for x in out)
    if total is None:
        warnings.append('no "Total portfolio" cell on the tab, so the holdings were not checked against a total')
    elif abs(parsed - total) > RECONCILE_TOLERANCE * abs(total):
        raise SheetLayoutError(f"holdings add up to ${parsed:,.2f} but the sheet's Total portfolio says ${total:,.2f}")
    return out, labels.get("positions as of"), warnings


def read_sheet(state: dict | None = None) -> tuple[list[dict], str | None, list[str]]:
    """Holdings from the Tracker tab: (rows, positions-as-of text, warnings)."""
    state = state if state is not None else {}
    gid, how = _find_tab(state)
    try:
        rows = _fetch_csv(gid)
    except httpx.HTTPStatusError as e:
        raise SheetLayoutError(f"the {TAB_NAME} tab did not download (HTTP {e.response.status_code}); is the sheet still shared by link?")
    sheet, as_of, warnings = parse_tab(rows)
    state["tab_gid"] = gid
    if how != "by name":
        warnings.append(f"found the {TAB_NAME} tab {how}")
    return sheet, as_of, warnings


def _cash_like(row: dict) -> bool:
    """Money-market funds trade at $1.00 a share; pending activity is unsettled cash."""
    desc = row.get("description", "").upper()
    return ("PENDING" in row["symbol"] or "MONEY MARKET" in desc
            or (row.get("price") == 1.0 and row.get("avg_cost") == 1.0))


def _notify_mac(title: str, message: str) -> None:
    """Best-effort desktop notification; silently skipped where osascript isn't available."""
    try:
        subprocess.run(["osascript", "-e", f"display notification {json.dumps(message)} with title {json.dumps(title)}"],
                       timeout=10, capture_output=True)
    except Exception:
        pass


def hy_fraction(meta: dict) -> float | None:
    """HY share of a security: 1 for HY, 0 for IG, `hy_share` for a mixed fund, None if it isn't credit."""
    if meta.get("bucket") == "MIXED":
        return meta["hy_share"]
    return {"HY": 1.0, "IG": 0.0}.get(meta.get("bucket"))


def _write(book_path: Path, book: dict) -> None:
    """Write to a temp file and rename, so a tool reading book.json mid-sync never sees half a file."""
    tmp = book_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(book, indent=2) + "\n")
    os.replace(tmp, book_path)


def _save_snapshot(sheet: list[dict]) -> None:
    """Keep the day's latest sheet reading; later syncs on the same day overwrite it."""
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    tmp = SNAPSHOTS / f"{today}.json.tmp"
    tmp.write_text(json.dumps({"date": today, "taken_at": dt.datetime.now().isoformat(timespec="seconds"), "positions": sheet}, indent=1))
    os.replace(tmp, SNAPSHOTS / f"{today}.json")


def sync(book_path: Path = BOOK, quiet: bool = False) -> dict:
    book = json.loads(book_path.read_text())
    now = dt.datetime.now().isoformat(timespec="seconds")
    state = _load_state()
    try:
        sheet, holdings_as_of, warnings = read_sheet(state)
    except SheetLayoutError as e:
        # The sheet changed shape or doesn't add up: keep the last good book and say so once.
        print(f"[{now}] Sheet layout problem ({e}); using book.json as last synced {book.get('synced_at', 'unknown')}.")
        if book.get("sheet_problem") != str(e):
            _notify_mac("MPSIF FI: holdings sheet changed", f"{e}. book.json keeps the last good holdings until this is fixed.")
            book["sheet_problem"] = str(e)
            _write(book_path, book)
        _save_state({**state, "failures": state.get("failures", 0) + 1})
        return book
    except Exception as e:
        # Usually the network. One miss is normal on a laptop; several in a row is a real problem.
        short = str(e).splitlines()[0][:160]
        print(f"[{now}] Sheet sync failed ({short}); using book.json as last synced {book.get('synced_at', 'unknown')}.")
        failures = state.get("failures", 0) + 1
        if failures == FAILURES_BEFORE_ALERT:
            _notify_mac("MPSIF FI: book.json is not updating",
                        f"The holdings sheet could not be read {failures} times in a row. Last synced {book.get('synced_at', 'unknown')}. See reports/sync.log.")
        _save_state({**state, "failures": failures})
        return book
    book.pop("sheet_problem", None)
    _save_state({**state, "failures": 0, "last_ok": now})

    securities = book.setdefault("securities", {})
    old = {p["symbol"]: p for p in book.get("positions", [])}
    previously_unmapped = {u["symbol"] for u in book.get("unmapped", [])}
    positions, unmapped, changes = [], [], []
    for row in sheet:
        sym = row["symbol"]
        if row.get("error"):
            unmapped.append({**row, "reason": row["error"]})
            if sym not in previously_unmapped:
                changes.append(f"{sym}: {row['error']}")
            continue
        if sym not in securities and _cash_like(row):
            securities[sym] = {"name": "Cash (classified automatically)", "sleeve": "cash", "bucket": "CASH", "duration": 0.0}
            changes.append(f"classified {sym} as cash")
        if sym not in securities:
            try:
                import classify   # loaded only when a new holding appears, so a Jev problem can't stop the sync
                securities[sym] = classify.classify(row)
                m = securities[sym]
                changes.append(f"auto-classified {sym} as {m['sleeve']}/{m['bucket']} (confidence {m['auto_confidence']:.2f})")
            except (Exception, SystemExit) as e:
                # Jev unreachable, or no key in this process (make_client exits): try again next sync.
                unmapped.append({**row, "reason": f"automatic classification failed ({type(e).__name__}); will retry"})
                if sym not in previously_unmapped:
                    changes.append(f"new holding {sym}: classification failed, will retry")
                continue
        meta = securities[sym]
        if "duration" not in row and meta.get("duration") is None:
            # No duration in the sheet (blank or #N/A) and none on file: can't measure it yet.
            unmapped.append({**row, "reason": "no duration in the sheet"})
            if sym not in previously_unmapped:
                changes.append(f"{sym} needs a duration in the sheet's Duration (yrs) column")
            continue
        # The sheet is the source for durations; keep its as-of date and source alongside.
        if "duration" in row and (row["duration"] != meta.get("duration") or meta.get("duration_estimated")):
            if meta.get("duration") is not None:
                changes.append(f"{sym} duration {meta['duration']:g} -> {row['duration']:g}"
                               + (" (sheet replaces estimate)" if meta.get("duration_estimated") else ""))
            meta["duration"] = row["duration"]
            meta.pop("duration_estimated", None)
            meta["duration_as_of"] = dt.date.today().strftime("%m/%d/%Y")   # the day the sheet's new figure was read
        positions.append({"symbol": sym, **meta, "shares": row["shares"], "market_value": row["market_value"],
                          "price": row.get("price")})
        prev = old.get(sym)
        if prev is None:
            changes.append(f"added {row['symbol']} ({row['shares']:g} shares)")
        elif prev["shares"] != row["shares"]:
            changes.append(f"{row['symbol']} shares {prev['shares']:g} -> {row['shares']:g}")
    sheet_symbols = {r["symbol"] for r in sheet}
    changes += [f"removed {s}" for s in old if s not in sheet_symbols]

    _save_snapshot(sheet)
    book["positions"] = positions
    book["unmapped"] = unmapped
    book["holdings_as_of"] = holdings_as_of
    book["synced_at"] = now
    _write(book_path, book)

    if not quiet:
        print(f"[{book['synced_at']}] Synced book.json from the holdings sheet (positions as of {holdings_as_of or 'not stated'}): {len(positions)} positions"
              + (f"; changes: {'; '.join(changes)}" if changes else "; no changes"))
    for w in warnings:
        print(f"  NOTE {w}")
    for u in unmapped:
        if u.get("reason"):
            hint = "" if "retry" in u["reason"] else "; fix it in the sheet"
            print(f"  UNMAPPED {u['symbol']} (${u['market_value']:,.0f}): {u['reason']}{hint}")
        else:
            print(f"  UNMAPPED {u['symbol']} (${u['market_value']:,.0f})")
    new = [u["symbol"] for u in unmapped if u["symbol"] not in previously_unmapped]
    if new:
        _notify_mac("MPSIF FI: holding needs attention",
                    f"{', '.join(new)} can't be measured yet (see reports/sync.log); the stop-loss check waits until it's fixed.")
    return book


if __name__ == "__main__":
    sync()
