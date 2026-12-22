"""Fed statement tracker: Jev reads each FOMC statement against the previous one.

Feeds the Market Strategist's weekly update and the duration memo. It never moves
duration; the rates budget in the stop-loss policy does that.

Usage:
  .venv/bin/python fedwatch.py                    # last 4 statements
  .venv/bin/python fedwatch.py --count 6
  .venv/bin/python fedwatch.py --notify           # email a new statement's reading to everyone (outbox only)
  .venv/bin/python fedwatch.py --notify --send    # actually send, via the Apps Script mailer
  .venv/bin/python fedwatch.py --if-new --notify --send   # what the background job runs: exits
                                                          # quietly unless a new statement is out
  .venv/bin/python fedwatch.py --mark-seen        # treat the latest statement as already emailed
"""

import argparse
import datetime as dt
import json
import os
import re
import time
from pathlib import Path

from email.message import EmailMessage

import httpx
from typesafe_sdk import Choice, Noul, Score

import notify
from edgar import USER_AGENT, html_to_text
from jev_client import make_client

FEED = "https://www.federalreserve.gov/feeds/press_monetary.xml"
OUT = Path(__file__).parent / "reports"
FED_SEEN = OUT / "fed_seen.json"  # statement dates already emailed
SHORT_DURATION = True  # the fund runs short duration vs the Agg

QUESTIONS = {
    "decision": Choice(
        instructions="What did the Committee decide about the federal funds target range in `current.text`?",
        criteria={"cut": "Lowered the target range", "hold": "Left the target range unchanged", "hike": "Raised the target range"},
    ),
    "stance": Score(
        instructions="Where does `current.text` place the Committee's policy direction for the coming meetings?",
        criteria=[
            "Clearly signals further rate cuts or easing ahead",
            "Leans toward easing but keeps options open",
            "Balanced; no clear direction for the next move",
            "Leans toward holding rates higher for longer or tightening",
            "Clearly signals rate hikes or further tightening ahead",
        ],
    ),
    "shift": Choice(
        instructions="Compared with `previous.text`, how has the Committee's message changed in `current.text`?",
        criteria={
            "more_dovish": "More inclined to ease, or more worried about growth or jobs than before",
            "unchanged": "Essentially the same message, apart from routine wording updates",
            "more_hawkish": "More inclined to tighten or hold, or more worried about inflation than before",
        },
    ),
    "inflation_concern": Noul(instructions="Does `current.text` describe inflation as elevated, persistent or a key risk?"),
    "labor_weakening": Noul(instructions="Does `current.text` say the labor market has softened, job gains have slowed, or unemployment has risen?"),
    "growth_slowing": Noul(instructions="Does `current.text` say economic activity has slowed or moderated?"),
    "balance_sheet_change": Noul(instructions="Does `current.text` announce a change to the Fed's balance sheet runoff or asset purchases?"),
    "dissent": Noul(instructions="Did any voting member dissent from the decision in `current.text`?"),
}


def latest_statement_date(client: httpx.Client) -> str:
    """Date of the newest FOMC statement in the feed; one small request, no Jev."""
    for attempt in range(3):  # the 30-minute job sometimes runs before the network is back after sleep
        try:
            resp = client.get(FEED)
            resp.raise_for_status()
            break
        except httpx.HTTPError:
            if attempt == 2:
                raise
            time.sleep(10)
    feed = resp.text
    for title, link in re.findall(r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", feed, re.S):
        if "FOMC statement" in title:
            d = re.search(r"monetary(\d{8})", link).group(1)
            return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    raise RuntimeError("no FOMC statement in the Fed feed")


def _seen_dates() -> set[str]:
    return set(json.loads(FED_SEEN.read_text())) if FED_SEEN.exists() else set()


def statements(client: httpx.Client, count: int) -> list[dict]:
    feed = client.get(FEED).text
    items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", feed, re.S)
    out = []
    for title, link in items:
        if "FOMC statement" not in title:
            continue
        link = re.sub(r"<!\[CDATA\[|\]\]>", "", link).strip()
        page = client.get(link).text
        body = re.search(r'(?s)<div class="col-xs-12 col-sm-8 col-md-8">(.*?)<div class="col-xs-12', page)
        text = html_to_text(body.group(1) if body else page)
        date = re.search(r"monetary(\d{8})", link).group(1)
        out.append({"date": f"{date[:4]}-{date[4:6]}-{date[6:]}", "url": link, "text": text[:20_000]})
        if len(out) == count + 1:  # one extra so the oldest has a previous statement
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--notify", action="store_true", help="email the latest statement's reading if not emailed before")
    ap.add_argument("--send", action="store_true", help="with --notify: send instead of writing to the outbox")
    ap.add_argument("--if-new", action="store_true", help="exit without calling Jev unless the latest statement is new")
    ap.add_argument("--mark-seen", action="store_true", help="record the latest statement as emailed, send nothing")
    args = ap.parse_args()

    http = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
    if args.mark_seen or args.if_new:
        latest = latest_statement_date(http)
        now = dt.datetime.now().isoformat(timespec="seconds")
        if args.mark_seen:
            FED_SEEN.write_text(json.dumps(sorted(_seen_dates() | {latest}), indent=1))
            print(f"[{now}] Marked FOMC statement {latest} as emailed.")
            return
        if latest in _seen_dates():
            print(f"[{now}] No new FOMC statement (latest {latest} already emailed).")
            return
        print(f"[{now}] New FOMC statement {latest}; running Jev.")
    stmts = statements(http, args.count)
    jev = make_client()

    rows = []
    for cur, prev in zip(stmts, stmts[1:]):
        state = {"current": {"date": cur["date"], "text": cur["text"]},
                 "previous": {"date": prev["date"], "text": prev["text"]}}
        a = jev.system_one(state, QUESTIONS).answers
        row = {
            "date": cur["date"],
            "url": cur["url"],
            "decision": a["decision"].choice,
            "stance": round(a["stance"].score, 2),
            "stance_conf": round(a["stance"].confidence, 2),
            "shift": a["shift"].choice,
            "shift_conf": round(a["shift"].confidence, 2),
            **{k: round(a[k].noul, 2) for k in QUESTIONS if a[k].type == "noul"},
        }
        # Policy in code: a confident dovish shift is a rally risk for a short-duration book.
        row["rates_alert"] = (
            "Dovish shift: rally risk to the short-duration view; strategist updates the memo"
            if SHORT_DURATION and row["shift"] == "more_dovish" and row["shift_conf"] >= 0.6 else ""
        )
        rows.append(row)
        print(f"{row['date']} {row['decision']:5} stance={row['stance']} ({row['stance_conf']}) "
              f"shift={row['shift']} ({row['shift_conf']}) {row['rates_alert']}")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    OUT.mkdir(exist_ok=True)
    (OUT / f"fed-{stamp}.json").write_text(json.dumps(rows, indent=1))
    lines = ["# Fed statement tracker", "",
             "Stance: 0 = clearly easing … 2 = balanced … 4 = clearly tightening.", "",
             "| Date | Decision | Stance (conf) | Shift vs prior (conf) | Inflation | Labor softer | Growth slower | Dissent | Alert |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['date']} | {r['decision']} | {r['stance']} ({r['stance_conf']}) | {r['shift']} ({r['shift_conf']}) | "
                     f"{r['inflation_concern']} | {r['labor_weakening']} | {r['growth_slowing']} | {r['dissent']} | {r['rates_alert'] or '-'} |")
    (OUT / f"fed-{stamp}.md").write_text("\n".join(lines) + "\n")
    print(f"\nSaved to {OUT}")
    if args.notify and rows:
        email_latest(rows, args.send)


STANCE_WORDS = ["clearly easing", "leaning toward easing", "balanced", "leaning toward holding or tightening", "clearly tightening"]


def _body(rows: list[dict]) -> str:
    r = rows[0]
    lines = [
        f"FOMC statement, {r['date']}: Jev's reading", "",
        f"Decision: {r['decision']}",
        f"Stance: {r['stance']} on a 0-4 scale ({STANCE_WORDS[round(r['stance'])]}), confidence {r['stance_conf']}",
        f"Change from the previous statement: {r['shift'].replace('_', ' ')}, confidence {r['shift_conf']}",
        f"Inflation described as elevated or a key risk: {r['inflation_concern']:.0%}",
        f"Labor market softening: {r['labor_weakening']:.0%}",
        f"Growth slowing: {r['growth_slowing']:.0%}",
        f"Balance sheet change: {r['balance_sheet_change']:.0%}",
        f"Dissent: {r['dissent']:.0%}", "",
        f"Rates alert: {r['rates_alert'] or 'none'}", "",
        "Recent statements (stance 0 = clearly easing, 4 = clearly tightening):",
    ]
    lines += [f"  {x['date']}  {x['decision']:5} stance {x['stance']}  {x['shift'].replace('_', ' ')}" for x in rows]
    lines += ["", f"Statement: {r['url']}", "",
              "Percentages are Jev's probability that the statement says this, not a measure of degree.",
              "This feeds the Market Strategist's weekly update; duration changes follow the rates budget, not this email."]
    return "\n".join(lines)


def email_latest(rows: list[dict], send: bool) -> None:
    latest = rows[0]
    seen = _seen_dates()
    if latest["date"] in seen:
        print(f"Notify: FOMC statement {latest['date']} already emailed.")
        return
    subject = f"[MPSIF FI] Fed tracker: {latest['date']} FOMC {latest['decision']}, {latest['shift'].replace('_', ' ')}"
    if latest["rates_alert"]:
        subject += " (rates alert)"
    body = _body(rows)
    msgs = []
    for addr in notify.all_recipients():  # one email each, so nobody sees the others' addresses
        m = EmailMessage()
        m["Subject"], m["To"] = subject, addr
        m["From"] = os.environ.get("MAIL_FROM", "mpsif-fi-monitor@localhost")
        m.set_content(body)
        msgs.append(m)
    sent = notify.deliver(msgs, send, "fed")
    if sent and len(sent) == len(msgs):
        FED_SEEN.write_text(json.dumps(sorted(seen | {latest["date"]}), indent=1))


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPError as e:
        # One line in the log instead of a traceback; the next scheduled check tries again.
        print(f"[{dt.datetime.now().isoformat(timespec='seconds')}] Fed feed unreachable ({type(e).__name__}: {e}); will retry next run.")
        raise SystemExit(1)
