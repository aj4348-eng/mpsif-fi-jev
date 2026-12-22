# MPSIF Fixed Income Stop-Loss Framework v3

**Principle.** The stop-loss restricts nothing in advance. Any duration, any rating (including CCC),
any sector and any position size the IC votes for is allowed, within the guidebook's rules on
permitted securities. The policy acts only when losses pass a threshold, and then it reviews,
de-risks or resets.

**What v3 changes from v2.3.**
- **Removed** (all restrictions in advance): the sizing rule and 1.0-year gap cap; the 25% HY cap;
  BB-only and sector HY content limits; issuer caps; the CCC ban; the $20k floor; the HY pool
  requirement; and the transition plan, which existed only to meet those limits.
- **Kept, as the mandate rather than the stop-loss:** HY at 50% of the credit book.
- **Thresholds widened** to fit a 50% HY, short-duration book (v2.3's Appendix B levels), so ordinary
  HY swings don't set off a stop.

## 0. Mandate (not part of the stop-loss)
HY is held at **50% of the 49% credit book** (≈24.5% of the fund):

| Band | HY share of the credit book | Action |
|---|---|---|
| Target | 50% | |
| Soft band | 45–55% | Rebalance within 10 trading days |
| Hard limit | 40–60% | Rebalance immediately |

Any rating counts as HY below BBB-. While a credit stage (section 3) or the fund reset (section 4)
is active, the band is suspended and the stage's target applies. The band is restored at re-entry.

## 1. Measurement
- **Loss:** relative total return vs. the Bloomberg U.S. Aggregate, measured from the high-water mark.
  The mark resets at adoption and after every reset or re-entry.
- **Timing:** formal triggers use the Friday close. Daily readings at 75% of any level send an early
  warning to the PM and Risk Officer. **A warning is information only; it doesn't restrict trading.**
- **Rates loss** = −Σ (fund key-rate duration − Agg key-rate duration) × change in Treasury yield, at
  2, 5, 10 and 30 years. **Credit loss** = total relative loss − rates loss.
- **Spread-based shadow measure:** credit loss excluding carry = Σ sleeve spread duration × change
  in sector spread since the high-water mark. If it passes the next credit stage while the
  total-return measure hasn't, that stage's **review** is triggered (never its de-risk action).

## 2. Rates budget

| Stage | Rates loss | Action |
|---|---|---|
| R1 Review | 1.0% | Strategist memo reading both the 10-year and 30-year moves; IC decides whether to keep the view |
| R2 De-risk | 1.8% | Cut the duration gap vs. the Agg in half |
| R3 Neutral | 2.5% | Duration gap ≤ 0.25 year (flat to the Agg); post-mortem |

Curve trades count against the same budget.

## 3. Credit budget

| Stage | Credit loss | Action |
|---|---|---|
| C1 Review | 2.5% | IC review of the credit thesis |
| C2 De-risk | 3.5% | Halve active credit risk: HY share of the credit book to 25%, starting with positions already under review |
| C3 Reset | 4.5% | Credit sleeves to an Agg-like IG credit allocation, duration-matched |

Every credit action is paired with a Treasury adjustment, so the fund's duration vs. the Agg is
unchanged unless an R-stage says otherwise.

## 4. Fund backstop
| Total relative loss | Action |
|---|---|
| 4.0% | Joint IC review of both budgets |
| 6.0% | Full reset to an Agg-tracking investment |

A trigger is not a cap: in a fast market, losses can pass a level before the weekly close catches
it. Stage skipping (section 8) applies.

## 5. Sector review levels
Loss of each sleeve relative to a peer matched to its IG/HY mix (LQD/HYG blends; EM via EMB / EM HY
indices; structured via an AAA/BB CLO ETF blend), measured over the sleeve's own high-water mark.

| Sleeve | L1 review | L2 de-risk (1.5×) |
|---|---|---|
| Technology / Media | 4.0% | 6.0% |
| Energy | 9.0% | 13.5% |
| Consumer / Retail | 2.5% | 4.0% |
| Financials | 5.0% | 7.5% |
| Healthcare | 4.0% | 6.0% |
| EM | 4.0% (interim) | 6.0% |
| Structured | 3.0% (interim) | 4.5% |

The five U.S. sector levels are the original deck's 90th-percentile results at 50/50 mixes. EM and
structured are interim and must be calibrated with the same method within 4 weeks of adoption.
**L1:** the analyst pair reports within 1 week. **L2:** the IC halves that sleeve's active tilt. There
is no full sector exit.

## 6. Individual positions
Each position is judged on its own loss against its sector peer since purchase (or since its last
review).

| | IG bond | HY bond (any rating) | ETF |
|---|---|---|---|
| Review: analyst pair reports within 3 business days | −3% vs. peer | −7% vs. peer | −2% vs. its benchmark in a month |
| Stop: sell, unless the IC votes to hold with a written memo within 1 week | −6% vs. peer | −15% vs. peer | — |

- **Credit events** (a missed coupon, default, distressed exchange or bankruptcy filing) trigger an
  immediate review within 1 business day; the IC decides. They are not automatic sales.
- The filing monitor's flags (Jev) are information for these reviews; they never restrict trades.
- Each pitch may set tighter stops of its own, written into the pitch.

## 7. Re-entry (after R2/R3, C2/C3 or a fund reset)
1. **Cooling-off:** at least 2 weeks for rates and 4 weeks for credit or a fund reset.
2. **Written memo:** the cause, what has changed, and the new stop levels.
3. **IC majority vote plus faculty approval.**
4. **Re-risk in thirds,** at least 2 weeks apart. The high-water mark resets at re-entry, and the
   HY band is restored.
5. **Second reset in a semester:** all thresholds shrink to two-thirds for the rest of the semester.

## 8. Execution and governance
- **Precedence:** fund backstop → rates and credit budgets → sector levels → individual positions.
  While a higher stage is active, no lower rule may add risk. Credit events always get their review.
- **Stage skipping:** a weekly close that passes more than one level lands at the highest level
  passed; the skipped stages' actions execute together.
- **Execution:** the decision is immediate. Execution is in thirds over up to 5 trading days with
  limit orders. The trader may not wait beyond day 5 for a better price.
- **Shock week:** a weekly loss of 1.0% in rates, 2.0% in credit, or 3.0% in total has the PM call an
  ad-hoc IC meeting under guidebook rule 10 (48 hours' notice). Pre-approved stage actions don't wait
  for it. Guidebook rule 12 (emergency meeting) is for exceptional cases: a loss at or beyond the 6.0%
  reset within a week, or a credit event.
- **Anti-stalling:** a stage that hasn't recovered halfway within 6 weeks goes to an IC vote on the
  next stage.
- **Pre-approval:** R2/R3, C2/C3 and the fund reset are pre-approved, so the trader can execute after
  faculty sign-off within 1 business day.

## 9. Vacation mode (guidebook rule 13)
- **ETFs:** stop-limit orders, with the stop at 2 standard deviations of the 3-month return
  distribution below the last close and the limit 1% below the stop. If a stop-limit hasn't filled by
  the next close, it becomes a pre-approved sell executed in thirds over 3 trading days.
- **Individual bonds:** pre-approved sell instructions at the section 6 stop levels.
- Stages reached during a vacation execute as pre-approved.

## 10. Reporting
The weekly Risk Officer report covers:
- relative return since the high-water mark;
- rates loss and credit loss vs. their stages;
- the shadow measure;
- the HY share vs. the 50% band;
- sector levels;
- positions near or past their review and stop levels;
- open reviews with due dates.

## 11. Adoption
1. Set the high-water mark at adoption.
2. Mark every threshold to market. Any already passed gets an IC vote: act, or re-base it with a
   written reason.
3. **Today's book:** HY is 42.9% of the credit book, below the 45% soft band, so the mandate (not the
   stop-loss) requires rebalancing toward 50% within 10 trading days.
4. Calibrate the EM and structured sector levels within 4 weeks.

## What the IC accepts
With no position limits, losses are bounded only by the thresholds. At 50% HY and a 3-year duration
gap, a hard landing (the credit stress of v2.3's Appendix A plus an 80bp rally) is about 4.3% credit
plus 2.4% rates ≈ **6.7% relative**, past the 6.0% reset. A fast move can carry losses beyond the reset
level before the weekly close and 5-day execution catch it. The IC records that it accepts this.
