"""Checks for the holdings sheet reader. No network and no Jev.

Run: .venv/bin/python tests/test_sync_book.py   (also works under pytest)
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sync_book as sb

FIX = Path(__file__).parent / "fixtures"
HEAD = ["", "Symbol", "Shares", "Avg cost", "Manual price", "Price", "Market value", "Duration (yrs)", "", "", ""]


def rows(name):
    return list(csv.reader(open(FIX / name, newline="")))


def tab(*body, total=None, extra=()):
    out = [HEAD] + [list(r) + [""] * (len(HEAD) - len(r)) for r in body]
    if total is not None:
        out[1][9:11] = ["Total portfolio", total]
    return out + [list(r) for r in extra]


def raises(fn, text):
    try:
        fn()
    except sb.SheetLayoutError as e:
        assert text in str(e), str(e)
        return
    raise AssertionError("expected a SheetLayoutError")


def test_tracker_tab_as_rebuilt_on_nov_21():
    sheet, as_of, warnings = sb.parse_tab(rows("tracker_2026-11-22.csv"))
    by = {r["symbol"]: r for r in sheet}
    assert sorted(by) == ["HYG", "IEF", "JAAA", "LQD", "MBB", "SHY", "SPAXX", "TLH", "VBIL", "VWOB"]
    assert abs(by["HYG"]["shares"] - 2030.924) < 0.001 and abs(by["LQD"]["shares"] - 1442.149) < 0.001
    assert by["SPAXX"]["shares"] == 13274.38 and by["MBB"]["duration"] == 5.72
    assert by["HYG"]["sections"] == ["Financials", "Technology", "C&R", "Energy", "Healthcare"]
    assert by["HYG"]["price"] == 76.33 and abs(by["HYG"]["avg_cost"] - 77.27) < 0.01
    assert abs(sum(r["market_value"] for r in sheet) - 910764.65) < 1.0
    assert as_of == "Nov 21, 2026 5:28 PM ET" and warnings == []


def test_section_headings_and_placeholders_never_become_holdings():
    sheet, _, _ = sb.parse_tab(rows("tracker_2026-11-22.csv"))
    names = {r["symbol"] for r in sheet}
    assert not names & {"MBS", "US TREASURIES", "CORPORATE", "FINANCIALS", "TECHNOLOGY", "C&R", "ENERGY", "EM",
                        "STRUCTURED PRODUCTS", "HEALTHCARE", "OTHER...", "PENDING ACTIVITY"}


def test_pending_activity_with_a_value_counts_as_cash():
    # The row has no shares, and the sheet's total includes it: leaving it out froze the book on Dec 2 to 10, 2026.
    body = [("", "MBB", "10", "$90.00", "", "$90.00", "$900.00", "5.7"),
            ("", "Pending activity", "", "", "", "", "$100.00", ""),
            ("", "Corporate", "", "", "", "", "", ""),
            ("", "HYG", "1", "$77.00", "", "$76.00", "$76.00", "3.1")]
    sheet, _, _ = sb.parse_tab(tab(*body, total="$1,076.00"))
    by = {r["symbol"]: r for r in sheet}
    assert sorted(by) == ["HYG", "MBB", "PENDING ACTIVITY"] and by["HYG"]["sections"] == ["Corporate"]
    pending = by["PENDING ACTIVITY"]
    assert pending["market_value"] == 100.0 and pending["price"] == 1.0 and pending["duration"] == 0.0 and sb._cash_like(pending)
    owed = [body[0], ("", "Pending activity", "", "", "", "", "-$100.00", "")]
    sheet, _, _ = sb.parse_tab(tab(*owed, total="$800.00"))
    assert {r["symbol"]: r["market_value"] for r in sheet} == {"MBB": 900.0, "PENDING ACTIVITY": -100.0}
    raises(lambda: sb.parse_tab(tab(*body, total="$976.00")), "holdings add up to")


def test_columns_are_found_by_header_in_any_order():
    moved = [["Dur (yrs)", "Quantity", "Ticker", "Last Price ($)"], ["6.8", "10", "IEF", "$90.00"], ["", "", "Total portfolio", "$900.00"]]
    sheet, as_of, _ = sb.parse_tab(moved)
    assert sheet[0]["symbol"] == "IEF" and sheet[0]["market_value"] == 900.0 and sheet[0]["duration"] == 6.8 and as_of is None


def test_split_rows_are_added_up_and_the_typed_total_wins():
    body = [["", "Financials"], ["", "HYG", "50", "$77", "", "$76", "$3,800", "3.2"],
            ["", "Healthcare"], ["", "HYG", "50", "$77", "", "$76", "$3,800", "3.2"]]
    sheet, _, warnings = sb.parse_tab(tab(*body, total="$7,600"))
    assert len(sheet) == 1 and sheet[0]["shares"] == 100 and sheet[0]["market_value"] == 7600 and not warnings
    sheet, _, warnings = sb.parse_tab(tab(*body, extra=[["", "", "", "", "", "", "", "", "", "HYG shares held", "110"]]))
    assert sheet[0]["shares"] == 110 and sheet[0]["market_value"] == 8360 and any("using 110" in w for w in warnings)


def test_holdings_must_add_up_to_the_total():
    body = [["", "IEF", "10", "$90", "", "$90", "$900", "6.8"]]
    raises(lambda: sb.parse_tab(tab(*body, total="$1,900")), "add up to")
    sb.parse_tab(tab(*body, total="$900.40"))       # cents of drift between cells are fine


def test_a_tab_without_a_holdings_table_is_refused():
    raises(lambda: sb.parse_tab(rows("tracker_2026-11-22.csv")[1:]), "no header row")
    raises(lambda: sb.parse_tab([HEAD, ["", "MBS"]]), "no holdings")


def test_a_holding_with_no_price_is_flagged_not_dropped():
    sheet, _, _ = sb.parse_tab(tab(["", "NEWBOND", "10", "", "", "#N/A", "#N/A", ""], ["", "IEF", "10", "$90", "", "$90", "$900", "6.8"]))
    assert {r["symbol"]: r.get("error") for r in sheet} == {"NEWBOND": "no price or value in the sheet", "IEF": None}


def test_the_tab_is_found_by_name_and_old_copies_are_never_used():
    old = sb._tabs
    try:
        sb._tabs = lambda: {"Instructions": "8", "Tracker": "109", "Sheet1": "0"}
        assert sb._find_tab({"tab_gid": "626"}) == ("109", "by name")       # a rebuilt tab gets a new ID
        sb._tabs = lambda: {"Instructions": "8", "Sheet1": "0"}
        raises(lambda: sb._find_tab({"tab_gid": "626"}), 'no single tab named "Tracker"')
        sb._tabs = lambda: {"Tracker": "1", "tracker": "2"}
        raises(lambda: sb._find_tab({}), "no single tab")
        sb._tabs = lambda: {}                                                # the tab list could not be read
        assert sb._find_tab({"tab_gid": "109"})[0] == "109"
        raises(lambda: sb._find_tab({}), "no earlier tab ID")
    finally:
        sb._tabs = old


def _scratch_sync(read):
    """Run sync() against a copy of a small book, with the sheet replaced by `read`."""
    tmp = Path(tempfile.mkdtemp())
    book = {"securities": {"IEF": {"name": "IEF", "sleeve": "treasuries", "bucket": "GOV", "duration": 6.8, "duration_as_of": "11/12/2026"},
                           "LQD": {"name": "LQD", "sleeve": "us_corporate", "bucket": "IG", "duration": 7.6}},
            "positions": [{"symbol": "IEF", "shares": 10, "market_value": 900.0}, {"symbol": "LQD", "shares": 5, "market_value": 500.0}],
            "unmapped": [], "synced_at": "2026-11-21T15:29:24"}
    (tmp / "book.json").write_text(json.dumps(book))
    saved = (sb.read_sheet, sb.SNAPSHOTS, sb.STATE, sb._notify_mac)
    notes = []
    sb.read_sheet, sb.SNAPSHOTS, sb.STATE = read, tmp / "snapshots", tmp / "sync_state.json"
    sb._notify_mac = lambda title, message: notes.append(title)
    try:
        return [sb.sync(tmp / "book.json", quiet=True) for _ in range(4)], notes, tmp
    finally:
        sb.read_sheet, sb.SNAPSHOTS, sb.STATE, sb._notify_mac = saved


def test_sync_updates_positions_and_dates_a_changed_duration():
    sheet = [{"symbol": "IEF", "shares": 10.0, "price": 91.0, "market_value": 910.0, "avg_cost": 89.0, "duration": 6.7, "description": ""},
             {"symbol": "LQD", "shares": 4.0, "price": 100.0, "market_value": 400.0, "avg_cost": 99.0, "duration": 7.6, "description": ""},
             {"symbol": "SPAXX", "shares": 100.0, "price": 1.0, "market_value": 100.0, "avg_cost": 1.0, "duration": 0.0, "description": ""}]
    books, notes, tmp = _scratch_sync(lambda state: (sheet, "Nov 21, 2026 5:28 PM ET", []))
    b = books[0]
    by = {p["symbol"]: p for p in b["positions"]}
    assert by["LQD"]["shares"] == 4.0 and by["SPAXX"]["bucket"] == "CASH" and by["IEF"]["duration"] == 6.7
    assert b["securities"]["IEF"]["duration_as_of"] != "11/12/2026" and "duration_as_of" not in b["securities"]["LQD"]
    assert b["holdings_as_of"] == "Nov 21, 2026 5:28 PM ET" and not b["unmapped"] and not notes
    assert len(list((tmp / "snapshots").glob("*.json"))) == 1 and json.loads((tmp / "sync_state.json").read_text())["failures"] == 0


def test_a_broken_sheet_keeps_the_last_book_and_says_so_once():
    def broken(state):
        raise sb.SheetLayoutError('no single tab named "Tracker"')
    books, notes, _ = _scratch_sync(broken)
    assert all(b["positions"][1]["shares"] == 5 and b["synced_at"] == "2026-11-21T15:29:24" for b in books)
    assert notes == ["MPSIF FI: holdings sheet changed"]


def test_repeated_network_failures_raise_one_alert():
    def offline(state):
        raise OSError("network is down")
    books, notes, tmp = _scratch_sync(offline)
    assert notes == ["MPSIF FI: book.json is not updating"]          # on the third miss, and not again on the fourth
    assert json.loads((tmp / "sync_state.json").read_text())["failures"] == 4 and books[0]["positions"][1]["shares"] == 5


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"{len(tests)} passed")
