# MPSIF Fixed Income: Jev tools

Jev (TypeSafe's decision model) reads text and returns typed answers with probabilities.
Code keeps every number, threshold and decision. Nothing here trades: the IC votes,
the faculty advisor approves and the trader executes.

| Tool | Who uses it | What Jev judges | Run |
|---|---|---|---|
| `monitor.py` | Sleeve analysts, Risk Officer | 8-K / 6-K filings of single names the fund owns: event type, 11 review triggers, bondholder impact, pitch kill criteria. `--notify` emails new filings to each sleeve (`sleeves.json`) | `monitor.py --notify` |
| `fedwatch.py` | Market Strategist, whole team | FOMC statements: decision, stance, shift vs prior, inflation / labor / growth / dissent. `--notify` emails each new statement's reading to everyone in `sleeves.json`, one email per person | `fedwatch.py --notify` |
| `scorecard.py` | Analyst pairs, IC | Annual report: business durability, financial policy, liquidity, refinancing and event risk | `scorecard.py` |

Supporting files:

| File | Role |
|---|---|
| `loss_tracker.py` | Stop-loss v3 status: fund vs. AGG since the high-water mark, split into rates and credit, the spread shadow measure, and v3 stage, sector and position levels. Runs inside `book.py`; `--since` back-tests a window |
| `book.json`, `sync_book.py`, `classify.py`, `book.py` | The fund's positions, synced every 6 hours from the **Tracker** tab of the holdings Google Sheet (see "The holdings sheet" below). New holdings are classified automatically (rules for cash, Jev for the rest) and marked `auto` in `securities`. `book.py` is the mandate check: sleeve weights, HY/IG band, duration |
| `sleeves.json`, `notify.py`, `apps_script/MonitorMailer.gs` | Sleeve email recipients; per-sleeve emails (outbox by default, `--send` via the Apps Script mailer or SMTP) |
| `holdings.json` | Watchlist of candidate issuers for the monitor and scorecard (the book itself holds ETFs) |
| `questions.py`, `policy.py` | Monitor questions and the ESCALATE / REVIEW / CHECK / LOG rules |
| `edgar.py` | EDGAR filing lookup and text extraction |
| `jev_client.py` | Jev via TypeSafe directly or via OpenRouter's decisions endpoint |

Every tool writes a `.md` report and a `.json` file with the full answers to `reports/`.

## The holdings sheet

`sync_book.py` has one job: keep `book.json` matching what the fund holds. It reads one tab and nothing else.

What the sheet must keep for the sync to work:

- **A tab named "Tracker".** It is found by name, so rebuilding it or reordering tabs is fine. Renaming it is not. Old copies of the holdings on other tabs are never read.
- **Headers `Symbol` and `Shares`, and `Price` or `Market value`.** `Duration (yrs)` and `Avg cost` are read when present. Column order does not matter.
- **The `Total portfolio` cell.** The holdings must add up to it within 0.1%, which catches a row the sync could not read.
- **The sheet shared by link.**

What it copes with by design:

- Section headings and "other..." rows have no shares, so they are skipped.
- "Pending activity" is counted as cash when it carries a value, because `Total portfolio` includes it. (Before Dec 21, 2026 it was skipped, and a large pending amount stopped the book from updating on Dec 2 to 10.)
- A fund listed under several sectors (HYG and LQD under each corporate sleeve) is added up into one holding and checked against the `HYG shares held` cell. If the two differ, the typed cell wins and the log says so.
- `Positions as of` becomes `holdings_as_of` in `book.json`.

When it cannot read the sheet, it keeps the last good book and tells you: a desktop notification at once if the sheet changed shape, and after three failed syncs in a row for anything else. `reports/sync.log` has the reason. `reports/sync_state.json` holds the tab ID that last worked and the failure count.

A single-name bond needs a `securities` entry in `book.json` written by hand, because the sheet has no description to classify it from: `name`, `issuer_ticker`, `sleeve` (the team sleeve exactly as in `sleeves.json`: Healthcare, Energy, Financials, Media & Technology, Consumer / Retail), `bucket` (IG or HY, from the sheet's Credit column) and, once voted, `kill_criteria`. Without `issuer_ticker` the sync still guesses a sleeve and bucket, but the loss tracker cannot price the bond, leaves it out, and the Friday stop check waits. The 14 bonds held on Dec 21, 2026 were filled in that day; their kill criteria are still empty.

Check the reader with `.venv/bin/python tests/test_sync_book.py` (no network). The fixture in `tests/fixtures/` is the Tracker tab as of Nov 22, 2026.

## Investment Committee dashboard

`dashboard/build.py` makes one self-contained page for the committee: positions and sleeves against target,
fund against the Agg, duration and a parallel-shift table, every stop-loss level with the room left, the
duration views, trades first seen in the sheet, and the rates and spread backdrop. The layout follows what
investment committees are usually shown: key takeaways first, performance by period against the benchmark with
the added value beneath, attribution by decision, and a policy / current / active allocation table. It only reads: `book.json`,
`reports/snapshots/`, `loss_tracker.run()` (never `--notify`) and `dashboard/feed/views.csv`.

    .venv/bin/python dashboard/build.py --out /tmp/preview.html --plain     a plain copy to look at locally
    DASHBOARD_PASSPHRASE=... .venv/bin/python dashboard/build.py --out site/index.html

The published copy is encrypted in full (AES-256-GCM, key from the passphrase by PBKDF2 with 1,000,000 rounds) and
decrypted in the reader's browser. The file sits in a public repo so GitHub Pages can serve it, which means anyone
can download the ciphertext and guess at it offline. This repo is public, so the book and the daily snapshots can be read here
without the passphrase; it keeps casual visitors off the page and nothing more. It lives only in
the `DASHBOARD_PASSPHRASE` secret and with the PM. Never commit it, and never publish a `--plain` build.
To change the passphrase, set the secret again and run the workflow; the old one stops working at the next build,
though copies of the old page that someone saved still open with it.

The `IC dashboard` workflow rebuilds after every `Book sync` run and force-pushes a single commit to the Pages repo.
It does nothing until the two secrets and the `DASHBOARD_REPO` variable exist. If prices cannot be fetched the run
fails and the last good page stays up.

- `dashboard/feed/views.csv` is a copy of the Duration Tracker's `data/views.csv`, which is not on GitHub. Copy it
  in and push after a view is issued, adopted or closed, or the page shows the old status.
- Positions are as fresh as the holdings sheet. The page shows the sheet's date at the top and flags it past 7 days.
- Performance uses the loss tracker's series, so it agrees with the stop-loss figures. The weekly recap PDF is
  computed by the Duration Tracker and can differ: on Dec 15, 2026 the recap had the fund at +0.65% and this series
  at +0.56% (the Agg agreed at +1.25%), when the recap still left the 14 bonds out.
- Single-name bonds are priced from the sheet, so they show no return between sheet updates. The page says so
  whenever prices run past the sheet's date.
- The lock screen names nothing: no fund, no school. Anyone can load it; only the passphrase opens it.
- Not on the page because the data is not on file: key rate durations, yield to worst, OAS, ratings.

## Cloud runs (GitHub Actions)

This folder is a GitHub repo, so the scheduled jobs can run without the Mac being on. It is public so that the whole
Investment Committee can read every file, the history and each run. Secrets (mailer URL and token, API keys, the
dashboard passphrase) are GitHub secrets and are never in the files; `sleeves.json` and the Apps Script mailer stay
out of the repo through `.gitignore`. The workflows are in `.github/workflows/`:

| Workflow | When (New York time) | What it runs |
|---|---|---|
| Book sync | every 6 hours | `sync_book.py` |
| Stop-loss check | daily, 8 AM | `loss_tracker.py --notify` |
| Fed watch | 2:05, 2:35 and 4:05 PM | `launchd/fedwatch_job.sh`, which exits at once unless a statement is due |

Each run commits what it changed (`book.json`, `reports/snapshots/`, the state files and logs) back to `main` through `ci/push_state.sh`. A run that needs attention fails, and GitHub emails the repo owner: the book not updating, a Friday stop check on hold, the loss tracker unable to reach its data, or `fomc_dates.txt` run out. These replace the Mac's desktop notifications.

**Proving mode (set up Dec 21, 2026).** The cloud runs cannot send email yet: `SEND_FLAG` is empty in `stop-loss.yml` and `fed-watch.yml`, and the repo has no mailer secrets. The Mac's launchd jobs still do the real work. Until cutover the Mac and the cloud each keep their own state, so do not `git pull` in this folder.

While proving, a red run can mean something fired. With no `sleeves.json` in the cloud, a stop level or a new FOMC statement makes the run fail where the Mac would have emailed. The Mac still sends the real email.

Fed watch has a deadline: the next statement is Jan 27, 2027. A statement is only marked as handled once its email is sent, so in proving mode every run after that would read the feed and call Jev again, six times a day. Cut Fed watch over, or disable its workflow, before then.

**Cutover, one job at a time.**

1. Make the Mac's copy the new state on GitHub. Do not pull or rebase, which conflicts on every state file:
   ```
   git fetch origin
   git reset --soft origin/main
   git add -A
   git commit -m "Mac state at cutover"
   git push origin main
   ```
2. Unload that job's launchd agent.
3. For the two jobs that email: add the `MONITOR_MAILER_URL` and `MONITOR_MAILER_TOKEN` secrets and a `SLEEVES_JSON` secret, write `sleeves.json` from it in the workflow, and set `SEND_FLAG: "--send"`.
4. Before turning on `--send` for the stop-loss check, drop the address from the "Sent via Apps Script" line in `notify.py`. The workflow appends its output to the tracked `reports/stoploss.log`, so that line would put the members' addresses on GitHub.

Never have a launchd job and its workflow both able to send: the fund would get each email twice.

After cutover, pull before working here or before the Wednesday view runs, and push any hand edit to `securities` in `book.json`, or the cloud sync will not see it.

Kept off GitHub by `.gitignore`: `sleeves.json`, `apps_script/MonitorMailer.gs` and `reports/fedwatch.log` (they hold the fund members' email addresses), plus `reports/outbox/`.

## Setup

```bash
export OPENROUTER_API_KEY=...        # Jev via OpenRouter (~typesafe/jev-latest), or
export TYPESAFE_API_KEY=...          # Jev via TypeSafe directly (used first if both are set)
export SEC_USER_AGENT="MPSIF FI Monitor your-email@stern.nyu.edu"

# Sending sleeve emails from your NYU account via Apps Script (see below)
export MONITOR_MAILER_URL=https://script.google.com/macros/s/.../exec
export MONITOR_MAILER_TOKEN=...
```

## Sleeve emails via Apps Script

`apps_script/MonitorMailer.gs` is a small web app that sends the monitor's emails from your
NYU account with MailApp. It only accepts requests carrying its token, and only to the
sleeve addresses listed in it. You are BCC'd on every email.

1. Go to script.google.com while signed in with your NYU account. Create a new project
   (keep it separate from the digest script, so the two never share a `doPost`).
   Paste in `MonitorMailer.gs`.
2. Run `fimTestSend` once and approve the permissions. You should get a test email.
3. Run `fimCreateToken`, then copy the `MONITOR_MAILER_TOKEN=...` line from the log.
4. Deploy → New deployment → Web app. Execute as **Me**, Who has access **Anyone**. Copy the `/exec` URL.
5. In your shell: `export MONITOR_MAILER_URL=<url>` and `export MONITOR_MAILER_TOKEN=<token>`.
6. Check with `.venv/bin/python notify.py`, which sends nothing.

Then `monitor.py --notify` writes emails to `reports/outbox/` for review, and
`monitor.py --notify --send` sends them. If the sleeve team changes, update both
`sleeves.json` and `FIM_ALLOWED_RECIPIENTS`, then redeploy.

Without the two `MONITOR_MAILER_*` settings, `--send` falls back to SMTP
(`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`).

## Fed emails after each new FOMC statement

`fedwatch.py --if-new --notify --send` checks the Fed's feed (one small request). Only if
there is a FOMC statement not yet emailed does it run Jev and email the team. Statements
already handled are in `reports/fed_seen.json`; the September 16, 2026 statement is marked
as handled, so the next email goes out after the next statement.

The background job checks only when a statement is due. `fomc_dates.txt` lists the FOMC
statement days (the second day of each meeting, from the Fed's calendar). The launch agent runs
`launchd/fedwatch_job.sh` at 2:05, 2:35 and 4:05 PM and at login. Statements come out at 2:00 PM
New York time. The script checks the feed only while the latest statement day so far is missing
from `reports/fed_seen.json`, and exits at once otherwise. So it starts on a statement day and
keeps checking until that statement has been emailed. A run missed while the Mac sleeps starts on
wake, so a closed laptop delays the email but cannot lose it.

- The 2027 and 2028 dates are tentative until the Fed confirms them. Update `fomc_dates.txt` when
  the calendar changes. If the list runs out, the job checks every day and shows a notification.
- An unscheduled statement between meetings is not caught. Run the command above by hand.
- `launchd/fedwatch_job.sh --check` says whether it would run today; add a date to test that day.

To install the launch agent yourself
(it needs `OPENROUTER_API_KEY` and the `MONITOR_MAILER_*` settings in `~/.zshrc`):

```bash
cp launchd/edu.mpsif.fi.fedwatch.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.fedwatch.plist
```

The log is in `reports/fedwatch.log`. To stop it:
`launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.fedwatch.plist`

## Stop-loss emails to the whole fund

`loss_tracker.py --notify --send` emails everyone in `sleeves.json` (one email each) when a stop-loss
v3 level is newly passed: a rates, credit or fund stage, a shadow review, a sector level or a position
level. Triggers are formal at the Friday close, so it only acts when the latest close is a Friday it
hasn't evaluated yet, and only for levels passed since the last evaluation (`reports/stoploss_state.json`).
Early warnings are not emailed.

To run it every day at 8:00, install the job yourself:

```bash
cp launchd/edu.mpsif.fi.stoploss.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.stoploss.plist
```

The log is in `reports/stoploss.log`. To stop it:
`launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.stoploss.plist`

## Background book sync

A macOS launch agent (`~/Library/LaunchAgents/edu.mpsif.fi.syncbook.plist`) runs `sync_book.py`
every 6 hours and at login. The version in `launchd/` loads `~/.zshrc` so new holdings can be
classified with Jev on the next sync; install it with:

```bash
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.syncbook.plist
cp launchd/edu.mpsif.fi.syncbook.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.syncbook.plist
```

The 8:00 stop-loss job also syncs (and classifies) before checking a Friday. It updates `book.json`, saves the day's snapshot to `reports/snapshots/`
(the loss tracker's history) and never sends email. The log is in
`reports/sync.log`. To stop it:
`launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/edu.mpsif.fi.syncbook.plist`

Run each tool with `.venv/bin/python <tool>.py`. `monitor.py --dry-run` fetches filings without calling Jev.

All cutoffs are starting points. Calibrate them on past cases with known outcomes before
acting on any tool.
