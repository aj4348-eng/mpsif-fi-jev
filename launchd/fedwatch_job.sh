#!/bin/zsh
# MPSIF FI Fed watch. launchd runs this at 2:05, 2:35 and 4:05 PM and at login. A run missed
# while the Mac is asleep starts when it wakes.
#
# FOMC statements come out at 2:00 PM New York time on the second day of a meeting.
# fomc_dates.txt lists those days. This checks the Fed feed only while the latest statement day
# so far has not been emailed yet (reports/fed_seen.json). So it starts checking on a statement
# day and keeps checking until that statement has gone out, however long the Mac was closed.
# On every other run it exits before Python starts.
#
# If the list has no statement day left, it checks every day and says so, so a list that was
# never updated cannot hide a statement.
#
#   launchd/fedwatch_job.sh --check              would it run today?
#   launchd/fedwatch_job.sh --check 2026-12-09   would it run on that day, given what has been emailed so far?
cd "${JEV_DIR:-/Users/arsh/Desktop/jev}" || exit 1
DATES=fomc_dates.txt
SEEN=${FEDWATCH_SEEN:-reports/fed_seen.json}

TODAY=$(date +%F)
[[ "$1" == "--check" && -n "$2" ]] && TODAY="$2"
LISTED=$(grep -oE '^[0-9]{4}-[0-9]{2}-[0-9]{2}' "$DATES" 2>/dev/null | sort)
LAST=$(echo "$LISTED" | tail -1)
DUE=$(echo "$LISTED" | awk -v t="$TODAY" '$1 != "" && $1 <= t' | tail -1)   # latest statement day so far
NEXT=$(echo "$LISTED" | awk -v t="$TODAY" '$1 > t' | head -1)

RUN=0
STALE=0
if [[ -z "$LAST" || "$LAST" < "$TODAY" ]]; then
  WHY="fomc_dates.txt has no statement day left, so the feed is checked every day. Add the new dates."
  RUN=1
  STALE=1
elif [[ -n "$DUE" ]] && ! grep -q "\"$DUE\"" "$SEEN" 2>/dev/null; then
  WHY="the $DUE statement has not been emailed yet."
  RUN=1
elif [[ -n "$DUE" ]]; then
  WHY="the $DUE statement is already emailed. Next statement day: $NEXT."
else
  WHY="no statement day on the list has come yet. Next: $NEXT."
fi

if [[ "$1" == "--check" ]]; then
  [[ $RUN -eq 1 ]] && echo "$TODAY: would check the Fed feed, because $WHY" || echo "$TODAY: would skip, because $WHY"
  exit 0
fi
[[ $RUN -eq 0 ]] && exit 0

if [[ $STALE -eq 1 ]]; then
  echo "[$(date +%FT%T)] $WHY"
  osascript -e 'display notification "fomc_dates.txt has run out. Add the new FOMC dates." with title "MPSIF FI: Fed watch"' >/dev/null 2>&1
fi

# launchd starts a missed run the moment the Mac wakes, often before Wi-Fi is back. Wait up to 2 minutes.
for TRY in {1..12}; do
  curl -s -o /dev/null --max-time 5 https://www.federalreserve.gov/feeds/press_monetary.xml && break
  sleep 10
done

source ~/.zshrc >/dev/null 2>&1
cd "${JEV_DIR:-/Users/arsh/Desktop/jev}" || exit 1
# The cloud run (.github/workflows/fed-watch.yml) sets JEV_DIR, JEV_PYTHON and FEDWATCH_SEND. On the Mac none is set.
exec ${JEV_PYTHON:-.venv/bin/python} fedwatch.py --if-new --notify ${FEDWATCH_SEND---send}
