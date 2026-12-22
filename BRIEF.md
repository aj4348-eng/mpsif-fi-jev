# 8-K Trigger Monitor: How It Works

**Purpose.** Watches the 8-K filings of every issuer we hold and flags those that hit a
review trigger (a covenant change, guidance cut, credit event and so on). Analysts read only what matters,
and nothing is missed between IC meetings.

## The flow

1. **Fetch.** For each holding, pull its latest 8-Ks from SEC EDGAR: the filing plus any
   press-release exhibit (EX-99), trimmed to the substance.
2. **Ask Jev.** Send each filing to Jev, TypeSafe's decision model, in one request. Jev
   doesn't write text. It answers typed questions with probabilities.
3. **Apply policy.** Code turns those answers into an action. Jev never makes the call.
4. **Report.** A table sorted by urgency, plus the exact inputs sent, for audit.

## What Jev is asked (per filing)

| Question | Answer type | Example |
|---|---|---|
| What is the main event? | Choice of 10 | Earnings, debt financing, M&A, distress… |
| Did a trigger occur? (11 questions) | Probability of yes | Covenant amendment, guidance cut, CEO/CFO exit, default… |
| How does this affect bondholders? | Score on 5 levels | From "clearly positive" to "severe" |
| Does it hit a kill criterion from the pitch? | Probability of yes | One question per criterion |

## How answers become actions

| Action | Rule | Who acts |
|---|---|---|
| **ESCALATE** | Default or distress ≥ 0.7, or 8-K item 1.03 (bankruptcy) | A person confirms; under stop-loss v3 the IC reviews within 1 business day |
| **REVIEW** | Any trigger or kill criterion ≥ 0.7, or impact ≥ 2.5 | Analyst pair looks this week |
| **CHECK** | Any answer between 0.35 and 0.7, a split impact score, or an 8-K item flag (4.01, 4.02, 5.02, 2.04) | Someone takes a quick look |
| **LOG** | Everything else | Recorded only |

Two refinements:
- **Positive refinancings.** A covenant amendment inside a credit-positive deal (impact ≤ 1.0,
  deleveraging ≥ 0.7) opens a CHECK, not a REVIEW.
- **New debt and deleveraging** are reported but never open a review on their own.

## First test (20 recent 8-Ks, 10 sample issuers)

1 REVIEW (Community Health: weaker results), 4 CHECK, 15 LOG. These are stand-in issuers,
not our holdings. Jev correctly told CEO/CFO departures from other officer changes and caught
covenant language in Transocean's refinancing. Answers vary slightly between runs (by up to
0.09), so the lower cutoff was raised from 0.3 to 0.35. The four CHECKs and the REVIEW were
the same in the last two runs. Cost: well under one cent per run.

## Jev across the fund

The same approach (Jev judges text, code decides) now covers three jobs:

| Tool | Role it serves | First test |
|---|---|---|
| 8-K / 6-K trigger monitor | Analyst pairs, Risk Officer | 20 U.S. 8-Ks plus 4 EM 6-Ks (Petrobras, America Movil): 1 REVIEW, 4 CHECK |
| Fed statement tracker | Market Strategist | Last 3 FOMC statements: caught the September hike and July's 9–3 dissent; flags a dovish shift as a risk to the short-duration view |
| Issuer credit scorecard | Analyst pairs, IC | 11 issuers ranked; Transocean and Community Health weakest. Reruns stayed within about 1 point. Bank 10-Ks (JPM) aren't covered yet |

**Deliberately not Jev:** leverage and coverage come from XBRL figures in code (GAAP,
unadjusted, often missing). Trigger levels, the HY/IG band, drawdowns and every trade
decision also stay in code or with people.

## Limits

- Cutoffs are starting points. Calibrate them on past filings with known outcomes.
- The structured sleeve has no filings to monitor; CLO/ABS triggers still need market data.
- Filings over about 60k characters are cut off.
- It flags for people. It never trades. Execution stays with the IC, faculty approval and
  the trader.

## Running it

```bash
.venv/bin/python monitor.py --per-issuer 2
```

Needs `OPENROUTER_API_KEY` (Jev via OpenRouter) or `TYPESAFE_API_KEY`. Holdings and pitch
kill criteria go in `holdings.json`.
