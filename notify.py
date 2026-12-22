"""Email filing-monitor results to the people running each sleeve.

Only filings not emailed before are sent (tracked in reports/seen.json). Without --send,
emails are written to reports/outbox/ as .eml files for review.

--send uses the Apps Script mailer (apps_script/MonitorMailer.gs) when these are set:
  MONITOR_MAILER_URL=https://script.google.com/macros/s/.../exec  MONITOR_MAILER_TOKEN=...
Otherwise it falls back to SMTP:
  SMTP_HOST=smtp.gmail.com SMTP_PORT=587 SMTP_USER=you@stern.nyu.edu SMTP_PASSWORD=... MAIL_FROM=you@stern.nyu.edu

Run this file directly to check the settings without sending anything.
"""

import datetime as dt
import json
import os
import smtplib
from collections import defaultdict

import httpx
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "reports"
SEEN = OUT / "seen.json"
OUTBOX = OUT / "outbox"

ORDER = {"ESCALATE": 0, "REVIEW": 1, "CHECK": 2, "LOG": 3}
WHAT_TO_DO = {
    "ESCALATE": "Possible credit event. Confirm today and alert the PMs; stop-loss v3 calls for an IC review within 1 business day (no automatic sale).",
    "REVIEW": "Analyst pair should look this week. Flags are information; stop-loss actions follow losses, not flags.",
    "CHECK": "Read the filing and confirm whether it matters; no report needed if it doesn't.",
    "LOG": "No action; recorded for the weekly summary.",
}


def _seen() -> set[str]:
    return set(json.loads(SEEN.read_text())) if SEEN.exists() else set()


def _label(trigger: str, row: dict) -> str:
    """Show kill criteria by their pitch wording instead of kill_N."""
    base = trigger.split(" (")[0]
    if base.startswith("kill_"):
        return f'kill criterion "{row["kill_criteria"][int(base[5:])]}"'
    return trigger.replace("_", " ")


def _body(sleeve: str, rows: list[dict]) -> str:
    lines = [f"Filing monitor: {sleeve} sleeve", ""]
    for r in sorted(rows, key=lambda r: (ORDER[r["action"]], -r["impact"])):
        lines += [
            f"{r['action']}: {r['company']} ({r['ticker']}), {r['form']} filed {r['filed']}",
            f"  Positions: {', '.join(r['positions']) or '-'}",
            f"  Event: {r['event_type']}; bondholder impact {r['impact']} on a 0-4 scale "
            f"(0 = clearly positive, 4 = severe), confidence {r['impact_confidence']}",
            f"  Triggers hit: {'; '.join(_label(t, r) for t in r['hits']) or 'none'}",
            f"  Unsure: {'; '.join(_label(t, r) for t in r['unsure']) or 'none'}",
        ]
        if r["item_flags"]:
            lines.append(f"  8-K items: {', '.join(r['item_flags'])}")
        lines += [f"  What to do: {WHAT_TO_DO[r['action']]}", f"  Filing: {r['url']}", ""]
    lines += ["Flags come from Jev's reading of the filing; cutoffs are not yet calibrated. They inform reviews",
              "and never restrict trading; stop-loss v3 acts only when losses pass its thresholds.",
              "Read the filing before acting. This email does not approve or require any trade."]
    return "\n".join(lines)


def build_messages(rows: list[dict]) -> list[EmailMessage]:
    recipients = json.loads((ROOT / "sleeves.json").read_text())["recipients"]
    seen = _seen()
    by_sleeve = defaultdict(list)
    for r in rows:
        if r["accession"] not in seen:
            by_sleeve[r["sleeve"]].append(r)

    msgs = []
    for sleeve, srows in by_sleeve.items():
        to = recipients.get(sleeve)
        if not to:
            print(f"  no recipients configured for sleeve {sleeve!r}; {len(srows)} filing(s) not emailed")
            continue
        counts = {a: sum(r["action"] == a for r in srows) for a in ORDER}
        summary = ", ".join(f"{n} {a}" for a, n in counts.items() if n)
        msg = EmailMessage()
        msg["Subject"] = f"[MPSIF FI] {sleeve} filing monitor: {summary} ({dt.date.today()})"
        msg["To"] = ", ".join(to)
        msg["From"] = os.environ.get("MAIL_FROM", "mpsif-fi-monitor@localhost")
        msg.set_content(_body(sleeve, srows))
        msg.accessions = [r["accession"] for r in srows]
        msgs.append(msg)
    return msgs


def _post_mailer(emails: list[dict]) -> dict:
    """POST to the Apps Script web app. Google answers with a redirect to the result."""
    resp = httpx.post(os.environ["MONITOR_MAILER_URL"], timeout=60, follow_redirects=True,
                      json={"token": os.environ["MONITOR_MAILER_TOKEN"], "emails": emails})
    resp.raise_for_status()
    result = resp.json()
    if not result.get("ok"):
        raise RuntimeError(f"Apps Script mailer refused: {result.get('error')}")
    return result


MAILER_BATCH = 10  # FIM_MAX_EMAILS_PER_REQUEST in MonitorMailer.gs


def _send_apps_script(msgs: list[EmailMessage]) -> list[EmailMessage]:
    sent, result = [], {}
    for start in range(0, len(msgs), MAILER_BATCH):
        batch = msgs[start:start + MAILER_BATCH]
        emails = [{"id": str(i), "to": [a.strip() for a in m["To"].split(",")],
                   "subject": m["Subject"], "body": m.get_content()} for i, m in enumerate(batch)]
        result = _post_mailer(emails)
        for i in result["sent"]:
            sent.append(batch[int(i)])
            print(f"Sent via Apps Script: {batch[int(i)]['Subject']} -> {batch[int(i)]['To']}")
    print(f"MailApp quota left today: {result.get('quota_left')}")
    return sent


def _send_smtp(msgs: list[EmailMessage]) -> list[EmailMessage]:
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587))) as smtp:
        smtp.starttls()
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        for m in msgs:
            smtp.send_message(m)
            print(f"Sent via SMTP: {m['Subject']} -> {m['To']}")
    return msgs


def all_recipients() -> list[str]:
    """Everyone in sleeves.json, once each."""
    recipients = json.loads((ROOT / "sleeves.json").read_text())["recipients"]
    return list(dict.fromkeys(a for addrs in recipients.values() for a in addrs))


def deliver(msgs: list[EmailMessage], send: bool, label: str) -> list[EmailMessage]:
    """Send via the Apps Script mailer (or SMTP), or write to the outbox. Returns what was sent."""
    if send:
        return _send_apps_script(msgs) if os.environ.get("MONITOR_MAILER_URL") else _send_smtp(msgs)
    OUTBOX.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    for n, m in enumerate(msgs):
        path = OUTBOX / f"{stamp}-{label}-{n}.eml"
        path.write_bytes(bytes(m))
        print(f"Outbox: {path.name} -> {m['To']}")
    print("Not sent (outbox only). Rerun with --send to deliver; nothing is marked as sent until then.")
    return []


def notify_sleeves(rows: list[dict], send: bool = False) -> None:
    msgs = build_messages(rows)
    if not msgs:
        print("Notify: no new filings to email.")
        return
    sent = deliver(msgs, send, "filings")
    if sent:
        SEEN.write_text(json.dumps(sorted(_seen() | {a for m in sent for a in m.accessions}), indent=1))


if __name__ == "__main__":
    # Check the mail settings; sends nothing.
    if os.environ.get("MONITOR_MAILER_URL"):
        result = _post_mailer([])
        print(f"Apps Script mailer OK (token accepted); MailApp quota left today: {result.get('quota_left')}")
    else:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587))) as smtp:
            smtp.starttls()
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        print(f"SMTP login OK for {os.environ['SMTP_USER']}; MAIL_FROM={os.environ.get('MAIL_FROM', '(not set)')}")
