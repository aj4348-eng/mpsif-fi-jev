"""8-K trigger monitor: fetch recent filings for each holding, ask Jev, apply policy.

By default it covers the single names the fund owns (positions in book.json with an
`issuer_ticker`); ETFs are skipped. `--source watchlist` uses holdings.json instead.

Usage:
  .venv/bin/python monitor.py                       # owned single names (TYPESAFE_API_KEY or OPENROUTER_API_KEY)
  .venv/bin/python monitor.py --notify              # also email new filings to each sleeve (outbox only)
  .venv/bin/python monitor.py --notify --send       # actually send (needs SMTP_* settings, see notify.py)
  .venv/bin/python monitor.py --source watchlist --per-issuer 2
  .venv/bin/python monitor.py --dry-run             # fetch filings and save Jev states only
"""

import argparse
import datetime as dt
import json
import os
from pathlib import Path

import edgar
import notify
import sync_book
from jev_client import make_client
from policy import decide
from questions import build_questions

ROOT = Path(__file__).parent
OUT = ROOT / "reports"


def build_state(holding: dict, meta: dict, text: str) -> dict:
    return {
        "issuer": {"name": meta["company"], "ticker": meta["ticker"]},
        "holding": {"sleeve": holding["sleeve"], "credit_bucket": holding["bucket"]},
        "filing": {"form": meta["form"], "filed": meta["filed"], "items": meta["items"], "text": text},
    }


def owned_single_names(book_path: Path) -> list[dict]:
    """One entry per issuer the fund owns bonds of, merged across its bond positions."""
    issuers: dict[str, dict] = {}
    for p in json.loads(book_path.read_text())["positions"]:
        if "issuer_ticker" not in p:  # ETFs and Treasuries have no single issuer to monitor
            continue
        h = issuers.setdefault(p["issuer_ticker"], {
            "ticker": p["issuer_ticker"], "sleeve": p["sleeve"], "bucket": p["bucket"],
            "forms": p.get("forms", ["8-K", "8-K/A"]), "kill_criteria": [], "positions": []})
        h["positions"].append(p["symbol"])
        h["kill_criteria"] += [k for k in p.get("kill_criteria", []) if k not in h["kill_criteria"]]
    return list(issuers.values())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--per-issuer", type=int, default=1)
    ap.add_argument("--tickers", nargs="*")
    ap.add_argument("--source", choices=["book", "watchlist"], default="book")
    ap.add_argument("--book", default=str(ROOT / "book.json"))
    ap.add_argument("--no-sync", action="store_true", help="skip updating book.json from the holdings sheet")
    ap.add_argument("--notify", action="store_true", help="email filings not seen before to each sleeve")
    ap.add_argument("--send", action="store_true", help="with --notify: send via SMTP instead of writing to the outbox")
    args = ap.parse_args()

    if args.source == "book":
        if Path(args.book).resolve() == sync_book.BOOK.resolve() and not args.no_sync:
            sync_book.sync()
        holdings = owned_single_names(Path(args.book))
        if not holdings:
            print(f"No single-name positions in {args.book} (ETFs only); nothing to monitor.")
            return
    else:
        holdings = json.loads((ROOT / "holdings.json").read_text())["holdings"]
    if args.tickers:
        holdings = [h for h in holdings if h["ticker"] in {t.upper() for t in args.tickers}]

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    states_dir = OUT / f"states-{stamp}"
    states_dir.mkdir(parents=True, exist_ok=True)

    client = None if args.dry_run else make_client()

    rows = []
    for h in holdings:
        forms = tuple(h.get("forms", ["8-K", "8-K/A"]))
        for meta in edgar.recent_8ks(h["ticker"], args.per_issuer, forms):
            text = edgar.filing_text(meta)
            state = build_state(h, meta, text)
            questions = build_questions(h["kill_criteria"])
            (states_dir / f"{meta['ticker']}-{meta['accession']}.json").write_text(json.dumps(state, indent=1))
            row = {**{k: meta[k] for k in ("ticker", "company", "form", "filed", "accession", "items")},
                   "sleeve": h["sleeve"], "bucket": h["bucket"], "positions": h.get("positions", []),
                   "url": f"https://www.sec.gov/Archives/edgar/data/{int(meta['cik'])}/{meta['accession'].replace('-', '')}/{meta['primary_doc']}",
                   "chars": len(text)}
            if client:
                resp = client.system_one(state, questions)
                ans = resp.answers
                row.update(decide(ans, meta["items"]))
                row["event_type"] = ans["event_type"].choice
                row["event_confidence"] = round(ans["event_type"].confidence, 2)
                row["impact"] = round(ans["bondholder_impact"].score, 2)
                row["impact_confidence"] = round(ans["bondholder_impact"].confidence, 2)
                row["nouls"] = {k: round(a.noul, 2) for k, a in ans.items() if a.type == "noul"}
                row["kill_criteria"] = h["kill_criteria"]
                row["input_tokens"] = resp.usage.input_tokens
                row["model"] = resp.model
            rows.append(row)
            print(f"{meta['ticker']:5} {meta['filed']} items={','.join(meta['items']):12} "
                  f"chars={len(text):6} {row.get('action', 'dry-run')}")

    (OUT / f"run-{stamp}.json").write_text(json.dumps(rows, indent=1))
    if client:
        (OUT / f"run-{stamp}.md").write_text(render(rows))
        if args.notify:
            notify.notify_sleeves(rows, send=args.send)
    print(f"\nSaved to {OUT}")


def render(rows: list[dict]) -> str:
    order = {"ESCALATE": 0, "REVIEW": 1, "CHECK": 2, "LOG": 3}
    lines = ["# 8-K trigger monitor", "",
             "| Action | Issuer | Sleeve | Filed | Items | Event | Impact (conf) | Triggers hit | Unsure |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (order[r["action"]], -r["impact"])):
        lines.append(
            f"| {r['action']} | {r['ticker']} | {r['sleeve']} ({r['bucket']}) | {r['filed']} | "
            f"{', '.join(r['items'])} | {r['event_type']} ({r['event_confidence']}) | "
            f"{r['impact']} ({r['impact_confidence']}) | {', '.join(r['hits']) or '-'} | {', '.join(r['unsure']) or '-'} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
